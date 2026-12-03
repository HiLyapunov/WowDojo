# 钓鱼：声音识别与连续抛竿

此工具监听指定《魔兽世界》进程的声音，用已训练的两个水花特征识别咬钩，再通过 Forever Fishing 的空格绑定收竿。收竿后约 0.4 秒进入下一竿；单竿未识别也会在计时结束后继续下一竿。模型基于本机音量和当时的录音，其他玩家的水花或音量变化仍可能导致误判、漏判，需要重新调整音量门槛或训练模型。

## 准备

- Windows、Python 3.9 或更新版本和 NumPy；需要支持进程环回采集的 Windows 版本。
- Visual Studio C++ x64 构建工具和带 `audioclientactivationparams.h` 的 Windows SDK。构建时将临时文件放在 `E:\ChatGPT\Temp`，生成的 `capture.exe` 保存在本目录，不提交到 Git。
- 启用 Forever Fishing，确认空格能抛竿和收竿。调好游戏音量，确保游戏窗口处于前台。
- 将环境变量 `WOWDOJO_CLIENT` 设置为当前客户端 `Wow.exe` 的完整路径；未设置时使用输入模块中的默认路径。

在仓库根目录运行：

```powershell
$env:WOWDOJO_CLIENT = 'D:\path\to\Wow.exe'
powershell -ExecutionPolicy Bypass -File tools/fishing-audio/build-capture.ps1
python -B tools/fishing-audio/fish.py live --cast --casts 100 --wait-focus 120 --model tools/fishing-audio/combined-splash-v2.npz
```

一次最多 100 竿，完成后可以重新运行。每竿的录音写入仓库内 `outputs/fishing-audio/`，该目录被 Git 忽略；长期运行请留意磁盘空间。识别会跳过抛竿后最初 4 秒，默认最小声音强度为 `0.0025`，可通过 `--skip` 和 `--min-loudness` 调整。工具只接受 E 盘仓库内的录音路径。

按 Esc 停止。窗口失去焦点时暂停并等待游戏重新获得焦点；重新获得焦点后会重试当前竿。请确保切回游戏时可以安全抛竿。脚本输出 `reel` 表示已发送收竿按键，并不证明钓到了鱼或升级成功。

## 录音与识别检查

`record` 模式录音，`listen` 模式识别并报告水花但不自动收竿；两者默认都不会抛竿，添加 `--cast` 才会发送抛竿按键。例如：

```powershell
python -B tools/fishing-audio/fish.py listen --cast --wait-focus 120 --model tools/fishing-audio/combined-splash-v2.npz
python -B tools/fishing-audio/detector.py --help
```

录音可能包含游戏中的其他声音，请自行决定是否分享；仓库不包含原始录音。
