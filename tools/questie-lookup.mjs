import fs from 'node:fs';

// QuestieDB Forever stores each field as base64 CBOR, sometimes split across TOC lines.
const toc = fs.readFileSync(new URL('../outputs/questie/QuestieDB_Forever.toc', import.meta.url), 'utf8');
const rows = new Map();
for (const match of toc.matchAll(/^## X-([\w-]+): ([^\r\n]+)/gm)) rows.set(match[1], match[2]);

function decode(bytes) {
  let pos = 0;
  function read() {
    const header = bytes[pos++];
    const type = header >> 5;
    const tag = header & 31;
    if (type === 7) {
      if (tag === 22) return null;
      if (tag === 20 || tag === 21) return tag === 21;
      const format = {25: 2, 26: 4, 27: 8}[tag];
      if (!format) throw Error('Unsupported simple value ' + tag);
      const start = pos;
      pos += format;
      if (format === 8) return bytes.readDoubleBE(start);
      if (format === 4) return bytes.readFloatBE(start);
      const bits = bytes.readUInt16BE(start);
      const exponent = (bits >> 10) & 31;
      const fraction = bits & 1023;
      return (bits & 32768 ? -1 : 1) * (exponent ? 1 + fraction / 1024 : fraction / 1024) * 2 ** ((exponent || 1) - 15);
    }
    let n = tag;
    if (tag >= 24) {
      const width = 2 ** (tag - 24);
      if (width > 8) throw Error('Unsupported CBOR length');
      n = width === 8 ? Number(bytes.readBigUInt64BE(pos)) : bytes.readUIntBE(pos, width);
      pos += width;
    }
    if (type === 0) return n;
    if (type === 1) return -1 - n;
    if (type === 2 || type === 3) {
      const value = bytes.toString('utf8', pos, pos + n);
      pos += n;
      return value;
    }
    if (type === 4) return Array.from({length: n}, read);
    if (type === 5) return Object.fromEntries(Array.from({length: n}, () => [read(), read()]));
    throw Error('Unsupported CBOR type ' + type);
  }
  return read();
}
const [kind, id] = process.argv.slice(2);
const prefix = kind + '-' + id + '-';
const result = {};
for (const [key, raw] of rows) {
  if (!key.startsWith(prefix)) continue;
  const field = key.slice(prefix.length);
  if (field.includes('-')) continue;
  const chunks = /^~(\d+)~$/.exec(raw);
  const data = chunks ? Array.from({length: Number(chunks[1])}, (_, i) => {
    const part = rows.get(key + '-' + (i + 1));
    if (!part) throw Error('Missing chunk for ' + key);
    return part;
  }).join('') : raw;
  result[field] = decode(Buffer.from(data, 'base64'));
}
if (!Object.keys(result).length) throw Error('No record for ' + prefix);
console.log(JSON.stringify(result));
