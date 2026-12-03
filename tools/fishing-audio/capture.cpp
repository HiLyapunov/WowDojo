// Process-scoped WASAPI loopback. Usage: capture.exe WowPID [seconds]
// stdout is raw 16 kHz signed 16-bit mono PCM; diagnostics go to stderr.
#define NOMINMAX
#include <windows.h>
#include <audioclient.h>
#include <audioclientactivationparams.h>
#include <mmdeviceapi.h>
#include <wrl.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cwchar>
#include <vector>

using namespace Microsoft::WRL;

struct Failure {
    const char* stage;
    HRESULT result;
};
static void check(HRESULT hr, const char* stage) {
    if (FAILED(hr)) throw Failure{stage, hr};
}

class Activation final : public RuntimeClass<RuntimeClassFlags<ClassicCom>,
                                      IActivateAudioInterfaceCompletionHandler, FtmBase> {
public:
    HANDLE ready = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    HRESULT result = E_PENDING;
    ComPtr<IAudioClient> client;
    ~Activation() { if (ready) CloseHandle(ready); }
    STDMETHODIMP ActivateCompleted(IActivateAudioInterfaceAsyncOperation* op) override {
        HRESULT status = E_UNEXPECTED;
        ComPtr<IUnknown> audio;
        result = op->GetActivateResult(&status, &audio);
        if (SUCCEEDED(result)) result = status;
        if (SUCCEEDED(result)) result = audio.As(&client);
        SetEvent(ready);
        return S_OK;
    }
};

struct Handle {
    HANDLE value;
    ~Handle() { if (value) CloseHandle(value); }
};

static int capture(DWORD pid, double seconds) {
    Handle process{OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION | SYNCHRONIZE, FALSE, pid)};
    wchar_t path[32768];
    DWORD size = ARRAYSIZE(path);
    if (!process.value || !QueryFullProcessImageNameW(process.value, 0, path, &size))
        throw Failure{"open target process", HRESULT_FROM_WIN32(GetLastError())};
    const wchar_t* name = wcsrchr(path, L'\\');
    if (!name || _wcsicmp(name + 1, L"Wow.exe") != 0)
        throw Failure{"target must be Wow.exe", E_INVALIDARG};

    AUDIOCLIENT_ACTIVATION_PARAMS params{};
    params.ActivationType = AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK;
    params.ProcessLoopbackParams.TargetProcessId = pid;
    params.ProcessLoopbackParams.ProcessLoopbackMode = PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE;
    PROPVARIANT variant{};
    variant.vt = VT_BLOB;
    variant.blob.cbSize = sizeof(params);
    variant.blob.pBlobData = reinterpret_cast<BYTE*>(&params);
    auto callback = Make<Activation>();
    if (!callback || !callback->ready) throw Failure{"create activation callback", E_OUTOFMEMORY};
    ComPtr<IActivateAudioInterfaceAsyncOperation> operation;
    check(ActivateAudioInterfaceAsync(VIRTUAL_AUDIO_DEVICE_PROCESS_LOOPBACK, __uuidof(IAudioClient),
        &variant, callback.Get(), &operation), "start process loopback activation");
    if (WaitForSingleObject(callback->ready, 5000) != WAIT_OBJECT_0)
        throw Failure{"wait for process loopback activation", HRESULT_FROM_WIN32(ERROR_TIMEOUT)};
    check(callback->result, "activate process loopback");

    const DWORD rate = 16000;
    WAVEFORMATEX format{WAVE_FORMAT_PCM, 1, rate, rate * 2, 2, 16, 0};
    auto client = callback->client;
    check(client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_LOOPBACK |
        AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM,
        0, 0, &format, nullptr), "initialize PCM capture");
    Handle packet{CreateEventW(nullptr, FALSE, FALSE, nullptr)};
    if (!packet.value) throw Failure{"create packet event", HRESULT_FROM_WIN32(GetLastError())};
    ComPtr<IAudioCaptureClient> reader;
    check(client->GetService(IID_PPV_ARGS(&reader)), "obtain capture reader");
    check(client->SetEventHandle(packet.value), "attach packet event");
    check(client->Start(), "start capture");
    fprintf(stderr, "READY pid=%lu sample_rate=%lu channels=1 bits=16\n", pid, rate);
    fflush(stderr);
    const auto start = GetTickCount64();
    const auto limit = static_cast<ULONGLONG>(seconds * 1000);
    const auto maxFrames = static_cast<ULONGLONG>(seconds * rate);
    ULONGLONG framesWritten = 0;
    const HANDLE events[]{process.value, packet.value};
    std::vector<short> silence;
    while (GetTickCount64() - start < limit && framesWritten < maxFrames) {
        DWORD wait = WaitForMultipleObjects(2, events, FALSE, 50);
        if (wait == WAIT_TIMEOUT) continue;
        if (wait == WAIT_OBJECT_0) break;
        if (wait != WAIT_OBJECT_0 + 1) throw Failure{"wait for packet", HRESULT_FROM_WIN32(GetLastError())};
        UINT32 available;
        for (;;) {
            check(reader->GetNextPacketSize(&available), "query packet");
            if (!available || framesWritten >= maxFrames) break;
            BYTE* bytes;
            UINT32 frames;
            DWORD flags;
            check(reader->GetBuffer(&bytes, &frames, &flags, nullptr, nullptr), "read packet");
            if (flags & AUDCLNT_BUFFERFLAGS_SILENT) {
                silence.resize(frames);
                bytes = reinterpret_cast<BYTE*>(silence.data());
            }
            DWORD length = static_cast<DWORD>(std::min<ULONGLONG>(frames, maxFrames - framesWritten)) * 2;
            DWORD written = 0;
            BOOL ok = WriteFile(GetStdHandle(STD_OUTPUT_HANDLE), bytes, length, &written, nullptr);
            auto error = ok ? ERROR_SUCCESS : GetLastError();
            check(reader->ReleaseBuffer(frames), "release packet");
            if (!ok && error == ERROR_BROKEN_PIPE) return 0;
            if (!ok || written != length) throw Failure{"write PCM", HRESULT_FROM_WIN32(ok ? ERROR_WRITE_FAULT : error)};
            framesWritten += length / 2;
        }
    }
    check(client->Stop(), "stop capture");
    return 0;
}

int wmain(int argc, wchar_t** argv) {
    if (argc < 2 || argc > 3) {
        fprintf(stderr, "Usage: capture.exe WowPID [seconds, default 45, max 3600]\n");
        return 2;
    }
    wchar_t* end = nullptr;
    DWORD pid = wcstoul(argv[1], &end, 10);
    if (!pid || *end) return 2;
    double seconds = argc == 3 ? wcstod(argv[2], &end) : 45;
    if (*end || !std::isfinite(seconds) || seconds <= 0 || seconds > 3600) return 2;
    try {
        check(CoInitializeEx(nullptr, COINIT_MULTITHREADED), "initialize COM");
        auto result = capture(pid, seconds);
        CoUninitialize();
        return result;
    } catch (const Failure& error) {
        fprintf(stderr, "%s failed (HRESULT 0x%08lx)\n", error.stage, static_cast<unsigned long>(error.result));
        return 1;
    }
}
