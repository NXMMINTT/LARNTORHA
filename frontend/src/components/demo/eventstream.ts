// AWS event-stream framing. Transcribe's WebSocket headers are UTF-8 strings (type 7).
const encoder = new TextEncoder();
const decoder = new TextDecoder("utf-8", { fatal: true });
const MAX_MESSAGE_BYTES = 16 * 1024 * 1024;
const crcTable = Uint32Array.from({ length: 256 }, (_, n) => {
  for (let bit = 0; bit < 8; bit++) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n >>> 0;
});

export function crc32(bytes: Uint8Array): number {
  let crc = 0xffffffff;
  for (const byte of bytes) crc = crcTable[(crc ^ byte) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

export interface StreamMessage {
  headers: Record<string, string>;
  payload: Uint8Array;
}

export function encodeEventStream(
  headers: Record<string, string>,
  payload: Uint8Array,
): ArrayBuffer {
  const entries = Object.entries(headers).map(([name, value]) => [
    encoder.encode(name),
    encoder.encode(value),
  ]);
  let headerLength = 0;
  for (const [name, value] of entries) {
    if (!name.length || name.length > 255 || value.length > 65535)
      throw new Error("Invalid header");
    headerLength += 4 + name.length + value.length;
  }
  const bytes = new Uint8Array(16 + headerLength + payload.length);
  const view = new DataView(bytes.buffer);
  view.setUint32(0, bytes.length);
  view.setUint32(4, headerLength);
  view.setUint32(8, crc32(bytes.subarray(0, 8)));
  let offset = 12;
  for (const [name, value] of entries) {
    bytes[offset++] = name.length;
    bytes.set(name, offset);
    offset += name.length;
    bytes[offset++] = 7;
    view.setUint16(offset, value.length);
    offset += 2;
    bytes.set(value, offset);
    offset += value.length;
  }
  bytes.set(payload, offset);
  view.setUint32(bytes.length - 4, crc32(bytes.subarray(0, -4)));
  return bytes.buffer;
}

export function encodeAudioEvent(payload: Uint8Array = new Uint8Array(0)): ArrayBuffer {
  return encodeEventStream(
    {
      ":message-type": "event",
      ":event-type": "AudioEvent",
      ":content-type": "application/octet-stream",
    },
    payload,
  );
}

export function decodeEventStream(bytes: Uint8Array): StreamMessage {
  if (bytes.length < 16) throw new Error("Truncated event-stream message");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const length = view.getUint32(0);
  const headerEnd = 12 + view.getUint32(4);
  if (length !== bytes.length || length > MAX_MESSAGE_BYTES || headerEnd > length - 4) {
    throw new Error("Invalid event-stream length");
  }
  if (
    view.getUint32(8) !== crc32(bytes.subarray(0, 8)) ||
    view.getUint32(length - 4) !== crc32(bytes.subarray(0, -4))
  ) {
    throw new Error("Invalid event-stream CRC");
  }
  const headers: Record<string, string> = Object.create(null);
  let offset = 12;
  while (offset < headerEnd) {
    const nameLength = bytes[offset++];
    if (!nameLength || offset + nameLength + 3 > headerEnd) throw new Error("Invalid header");
    const name = decoder.decode(bytes.subarray(offset, offset + nameLength));
    offset += nameLength;
    if (bytes[offset++] !== 7) throw new Error("Unsupported event-stream header type");
    const valueLength = view.getUint16(offset);
    offset += 2;
    if (offset + valueLength > headerEnd) throw new Error("Invalid header value");
    headers[name] = decoder.decode(bytes.subarray(offset, offset + valueLength));
    offset += valueLength;
  }
  return { headers, payload: bytes.slice(headerEnd, length - 4) };
}

/** Accept both split frames and multiple event-stream messages in one WebSocket message. */
export class EventStreamDecoder {
  private pending = new Uint8Array(0);

  push(chunk: Uint8Array): StreamMessage[] {
    const bytes = new Uint8Array(this.pending.length + chunk.length);
    bytes.set(this.pending);
    bytes.set(chunk, this.pending.length);
    const messages: StreamMessage[] = [];
    let offset = 0;
    while (bytes.length - offset >= 12) {
      const view = new DataView(bytes.buffer, offset);
      const length = view.getUint32(0);
      if (
        length < 16 ||
        length > MAX_MESSAGE_BYTES ||
        view.getUint32(4) > length - 16 ||
        view.getUint32(8) !== crc32(bytes.subarray(offset, offset + 8))
      ) {
        throw new Error("Invalid event-stream prelude");
      }
      if (bytes.length - offset < length) break;
      messages.push(decodeEventStream(bytes.subarray(offset, offset + length)));
      offset += length;
    }
    this.pending = bytes.slice(offset);
    return messages;
  }
}
