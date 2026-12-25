const SANS = "'Plus Jakarta Sans Variable', -apple-system, BlinkMacSystemFont, sans-serif";

export function renderSerialPacketDiagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 194" width="720" height="194" role="img" aria-label="24-byte DR v2 USB serial command frame: 2-byte header 0x44 0x52, version 0x02, flags, uint32 sequence counter, int32 left and right wheel targets, int16 ladder lift, belt and gate, and 2-byte CRC-16.">
      <rect width="720" height="194" fill="#141414"/>
      <text x="59" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">0-1</text>
      <text x="117" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">2</text>
      <text x="169" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">3</text>
      <text x="238" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">4-7</text>
      <text x="317" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">8-11</text>
      <text x="395" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">12-15</text>
      <text x="465" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">16-17</text>
      <text x="527" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">18-19</text>
      <text x="589" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">20-21</text>
      <text x="658" y="34" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">22-23</text>

      <rect x="24" y="46" width="70" height="72" fill="#1a1a1a" stroke="#f5f5f5" stroke-width="1.3"/>
      <text x="59" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">44 52</text>
      <text x="59" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Header 'DR'</text>

      <rect x="94" y="46" width="46" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="117" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">0x02</text>
      <text x="117" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Ver</text>

      <rect x="140" y="46" width="58" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="169" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">flags</text>
      <text x="169" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Start</text>

      <rect x="198" y="46" width="80" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="238" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">seq</text>
      <text x="238" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Counter</text>

      <rect x="278" y="46" width="78" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="317" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">left</text>
      <text x="317" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Wheel</text>

      <rect x="356" y="46" width="78" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="395" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">right</text>
      <text x="395" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Wheel</text>

      <rect x="434" y="46" width="62" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="465" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">lift</text>
      <text x="465" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Ladder</text>

      <rect x="496" y="46" width="62" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="527" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">belt</text>
      <text x="527" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Chain</text>

      <rect x="558" y="46" width="62" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="589" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">gate</text>
      <text x="589" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Actuator</text>

      <rect x="620" y="46" width="76" height="72" fill="#1a1a1a" stroke="#f5f5f5" stroke-width="1.3"/>
      <text x="658" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">CRC-16</text>
      <text x="658" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Checksum</text>

      <line x1="24" y1="142" x2="696" y2="142" stroke="rgba(255,255,255,0.2)"/>
      <text x="360" y="166" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="11" font-weight="500">24-byte DR v2 command frame · USB serial 50 Hz · Teensy 250 ms watchdog</text>
    </svg>
  </div>
  <figcaption class="figure-caption">24-byte <code>DR</code> v2 command frame streamed over USB serial at 50 Hz from <code>innex_drive_bridge</code> to the Teensy 4.1. A CRC-16 mismatch or 250 ms of silence disarms the Teensy.</figcaption>
</figure>`;
}

export function renderSkidSteerMathBlock() {
  return `
<div class="math-block" role="math" aria-label="left wheel speed equals v minus omega times track width over 2; right wheel speed equals v plus omega times track width over 2">
  <div class="math-row">
    <span>v<sub>left</sub> = v &minus; (&omega; &times; track / 2)</span>
  </div>
  <div class="math-row">
    <span>v<sub>right</sub> = v + (&omega; &times; track / 2)</span>
  </div>
</div>`;
}

export function renderOusterMathBlock() {
  return `
<div class="math-block" role="math" aria-label="nearest level-ground hit equals optical height divided by tan 21.2 degrees equals 0.70 divided by 0.388 equals 1.80 metres">
  <div class="math-row">
    <span>nearest ground hit =</span>
    <span class="math-frac">
      <span class="math-num">0.70 m</span>
      <span class="math-den">tan(21.2&deg;)</span>
    </span>
    <span>= <span class="math-accent">1.80 m</span></span>
  </div>
</div>`;
}
