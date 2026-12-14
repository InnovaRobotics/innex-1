const SANS = "'Plus Jakarta Sans Variable', -apple-system, BlinkMacSystemFont, sans-serif";

function renderImageFigure(src, alt, caption, dims = null) {
  const dimAttrs = dims ? ` width="${dims.width}" height="${dims.height}"` : "";
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <img src="${src}" alt="${alt}"${dimAttrs} loading="lazy" decoding="async"/>
  </div>
  <figcaption class="figure-caption">${caption}</figcaption>
</figure>`;
}

export function renderHardwareConnectionsDiagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 280" width="720" height="280" role="img" aria-label="INNEX-1 hardware architecture showing Ouster OS1-128 and two OAK-D Pro cameras connected to the Jetson Orin Nano Super, dual-band Wi-Fi via GL-A1300 to Mission Control, USB serial to Teensy 4.1 driving three Sabertooth 2x32 controllers, bucket ladder, and dump actuators behind a hardware E-stop.">
      <rect width="720" height="280" fill="#141414"/>
      <defs>
        <marker id="hw-w" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#f5f5f5" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
      </defs>
      <text x="108" y="24" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">SENSORS</text>
      <text x="352" y="24" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">COMPUTE &amp; LINK</text>
      <text x="596" y="24" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">ACTUATION &amp; SAFETY</text>

      <rect x="24" y="64" width="168" height="58" fill="#191919" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="108" y="88" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">Ouster OS1-128</text>
      <text x="108" y="108" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Ethernet UDP · 6-axis IMU</text>

      <rect x="24" y="156" width="168" height="58" fill="#191919" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="108" y="180" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">2x OAK-D Pro</text>
      <text x="108" y="200" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">USB 3.0 · Stereo &amp; H.264</text>

      <rect x="262" y="42" width="180" height="54" fill="#191919" stroke="rgba(255,255,255,0.28)"/>
      <text x="352" y="64" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">Mission Control</text>
      <text x="352" y="82" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Laptop · Gamepad · GL-A1300</text>

      <line x1="352" y1="96" x2="352" y2="146" stroke="#f5f5f5" stroke-width="1.2" stroke-dasharray="4 3" marker-end="url(#hw-w)"/>
      <text x="362" y="124" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="500">2.4/5 GHz Wi-Fi</text>

      <rect x="262" y="150" width="180" height="68" fill="#141414" stroke="#f5f5f5" stroke-width="1.5"/>
      <text x="352" y="176" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">Jetson Orin Nano</text>
      <text x="352" y="196" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">ROS 2 Jazzy · 25 W</text>

      <rect x="512" y="42" width="184" height="58" fill="#191919" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="604" y="66" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">Teensy 4.1</text>
      <text x="604" y="86" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">USB serial 50 Hz · 250 ms WDT</text>

      <rect x="512" y="124" width="184" height="58" fill="#191919" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="604" y="146" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">3x Sabertooth 2x32</text>
      <text x="604" y="164" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10">6 wheels (+ sep. BLDC / dump)</text>

      <rect x="512" y="206" width="184" height="50" fill="#141414" stroke="#f5f5f5" stroke-dasharray="4 3"/>
      <text x="604" y="228" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11" font-weight="600">Hardware E-Stop</text>
      <text x="604" y="245" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10">Direct battery cutoff</text>

      <g stroke="rgba(255,255,255,0.55)" stroke-width="1.2" fill="none" marker-end="url(#hw-w)">
        <path d="M 192 93 L 226 93 L 226 174 L 258 174"/>
        <path d="M 192 185 L 258 185"/>
        <path d="M 442 184 L 478 184 L 478 71 L 508 71"/>
        <path d="M 604 100 L 604 120"/>
        <path d="M 604 182 L 604 202" stroke-dasharray="3 3"/>
      </g>
    </svg>
  </div>
  <figcaption class="figure-caption">Physical data and safety path: sensors feed the Jetson Orin Nano Super, which links to mission control over dual-band Wi-Fi via the GL-A1300 router and streams 50 Hz USB serial frames to the Teensy 4.1 driving three Sabertooth 2x32 controllers behind a hardware E-stop.</figcaption>
</figure>`;
}

export function renderSubsystemLoopDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-subsystem-loop.jpg"),
    "Closed-loop robotics pipeline from Sensors through Localisation, Perception, Navigation, and Drive Control back through Physical Motion and Arena.",
    "The rover runs a continuous sense-plan-act loop: raw sensor readings update the pose estimate and terrain costmap, which drive path planning and six-wheel motor commands.",
    getDims?.("images/diagram-subsystem-loop.jpg")
  );
}

export function renderIcpWallDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-icp-walls.jpg"),
    "Two-panel LiDAR wall scan matching diagram comparing consecutive scans 100 ms apart and aligning the rigid arena corner walls to recover true rover motion independent of wheel slip.",
    "Aligning consecutive 3D LiDAR scans against the rigid arena walls recovers how far the rover moved and turned over 100 ms, even when the tyres slip in loose regolith.",
    getDims?.("images/diagram-icp-walls.jpg")
  );
}

export function renderInteractiveKalmanFigure(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-kalman-fusion.jpg"),
    "Variance-weighted Kalman fusion probability curves showing wide wheel odometry (P = 0.09 at 2.0 m), narrow beacon fix (R = 0.01 at 1.6 m), and the sharper fused posterior at 1.64 m with Kalman gain K = 0.90.",
    "Variance-weighted fusion pulls the fused estimate (1.64 m) nine-tenths of the way towards the tighter beacon measurement (K = 0.90), producing a narrower uncertainty curve than either sensor alone.",
    getDims?.("images/diagram-kalman-fusion.jpg")
  );
}

export function renderInteractiveOusterFigure(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-ouster-fov.jpg"),
    "Side-profile optical geometry of the Ouster OS1-128 mounted at 0.94 m with a 42.4-degree vertical field of view, first level-ground hit at 2.42 m, and near blind zone covered by OAK-D stereo.",
    "At the provisional 0.94 m simulation riser height, the lowest Ouster OS1-128 beam (-21.2 degrees) first strikes level ground 2.42 m ahead of the rover, leaving the near dead zone to the front OAK-D Pro stereo camera.",
    getDims?.("images/diagram-ouster-fov.jpg")
  );
}

export function renderPositiveNegativeObstaclesDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-obstacles.jpg"),
    "Side-profile comparison between a positive obstacle (boulder above 10 cm giving dense LiDAR returns) and a negative obstacle (crater drop leaving a shadow gap of missing returns).",
    "Rocks above the ground plane produce dense returns above expected floor height, whereas craters create a grazing shadow gap where expected ground returns vanish before hitting the far rim.",
    getDims?.("images/diagram-obstacles.jpg")
  );
}

export function renderCostmapInflationDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-costmap-inflation.jpg"),
    "Top-down 2D occupancy costmap grid showing lethal obstacle cells, inscribed rover half-width radius, inflation decay ring, and a smooth safe planner path around the inflated buffer.",
    "Inscribed-radius inflation marks guaranteed collisions for fast pruning, while the planner still checks the full 1.36 m by 0.675 m rectangular rover footprint through narrow gaps.",
    getDims?.("images/diagram-costmap-inflation.jpg")
  );
}

export function renderAiWorkspaceDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-ai-workspace.jpg"),
    "Four-stage AI-assisted engineering workflow: Repo Context, AI Agent, Verification (colcon build, pytest, CI), and Human Review with a targeted revision feedback loop.",
    "AI agents read repository instructions and skills first, run colcon build and automated tests locally, and hand concise diffs to a human reviewer before merge.",
    getDims?.("images/diagram-ai-workspace.jpg")
  );
}

export function renderInterfacesSystemDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-interfaces-system.jpg"),
    "End-to-end ROS 2 system architecture linking the Mission Control Laptop over dual-band Wi-Fi to the Jetson Orin Nano running Control, Localisation, Perception, and Autonomy stacks.",
    "Full software boundary between the Mission Control laptop (gamepad teleop, launcher, read-only Foxglove) and the four onboard ROS 2 Jazzy stacks on the Jetson Orin Nano over the dual-band competition Wi-Fi link.",
    getDims?.("images/diagram-interfaces-system.jpg")
  );
}

export function renderInterfacesMuxDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-interfaces-mux.jpg"),
    "Command multiplexer routing /cmd_vel/teleop and /cmd_vel/auto through command_mux gated by /autonomy_mode into drive_bridge and Teensy 4.1.",
    "Only one command source reaches the drive bridge at any instant. Flipping /autonomy_mode to false or triggering ABORT hands control back to teleop immediately.",
    getDims?.("images/diagram-interfaces-mux.jpg")
  );
}

export function renderInterfacesPerceptionDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-interfaces-perception.jpg"),
    "Perception and video pipeline splitting OAK-D Pro H.264 video to Foxglove, 5 Hz RGB to apriltag_ros, and 10 Hz depth plus Ouster points to hazard_detector and the Nav2 costmap.",
    "On-chip H.264 video streams straight to Foxglove for operator situational awareness while RGB frames feed AprilTag localisation and stereo depth fuses with LiDAR in the hazard detector.",
    getDims?.("images/diagram-interfaces-perception.jpg")
  );
}

export function renderInterfacesMissionFsmDiagram(resolveImg, getDims) {
  return renderImageFigure(
    resolveImg("images/diagram-interfaces-mission-fsm.jpg"),
    "Full Autonomy finite-state machine progressing through CHECK_READINESS, TRAVEL_TO_DIG, EXCAVATE, RETURN_TO_BERM, and DUMP with fault transitions to ABORT / FAILED.",
    "The mission coordinator verifies sensor readiness once before starting the autonomous run, then loops through dig, haul, and dump; any watchdog fault or operator abort drops straight into ABORT / FAILED and stops the motors.",
    getDims?.("images/diagram-interfaces-mission-fsm.jpg")
  );
}

/* Monochrome fallback schematics for the 4 diagrams queued past the image quota window */

export function renderRep105Diagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 300" width="720" height="300" role="img" aria-label="Comparison between a single coordinate frame where a 25 cm beacon fix causes a steering jump into a boulder, and the REP 105 map-to-odom-to-base_link chain where local steering stays smooth.">
      <rect width="720" height="300" fill="#141414"/>
      <defs>
        <marker id="m-arr-w" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#f5f5f5" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
        <marker id="m-arr-g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#9a9a9a" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
      </defs>
      <text x="20" y="24" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600" letter-spacing="0.06em">SINGLE FRAME: BEACON SNAP</text>
      <rect x="20" y="34" width="328" height="170" fill="#141414" stroke="rgba(255,255,255,0.16)"/>
      <path d="M 46 156 C 96 156, 130 90, 178 86" fill="none" stroke="#9a9a9a" stroke-width="1.5"/>
      <line x1="178" y1="86" x2="178" y2="120" stroke="#f5f5f5" stroke-width="1.5" stroke-dasharray="3 3" marker-end="url(#m-arr-w)"/>
      <path d="M 178 120 C 198 138, 212 146, 226 150" fill="none" stroke="#f5f5f5" stroke-width="1.6"/>
      <circle cx="246" cy="154" r="20" fill="#1c1c1c" stroke="#9a9a9a" stroke-width="1.3"/>
      <text x="246" y="190" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="11">Boulder</text>
      <text x="188" y="106" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="500">25 cm snap</text>
      <text x="46" y="56" fill="#9a9a9a" font-family="${SANS}" font-size="11">Controller jerks into obstacle</text>

      <text x="372" y="24" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600" letter-spacing="0.06em">REP 105: SMOOTH LOCAL STEERING</text>
      <rect x="372" y="34" width="328" height="170" fill="#141414" stroke="rgba(255,255,255,0.16)"/>
      <path d="M 400 132 C 454 132, 496 76, 566 76 C 610 76, 640 88, 670 92" fill="none" stroke="#9a9a9a" stroke-width="1.3" stroke-dasharray="5 4"/>
      <path d="M 400 164 C 454 164, 496 108, 566 108 C 610 108, 640 120, 670 124" fill="none" stroke="#f5f5f5" stroke-width="1.9"/>
      <line x1="400" y1="134" x2="400" y2="158" stroke="#f5f5f5" stroke-width="1.5" marker-end="url(#m-arr-w)"/>
      <text x="394" y="188" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="500">Origin shifts 25 cm</text>
      <circle cx="592" cy="154" r="20" fill="#1c1c1c" stroke="#9a9a9a" stroke-width="1.3"/>
      <text x="592" y="190" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="11">Boulder cleared</text>
      <text x="398" y="56" fill="#9a9a9a" font-family="${SANS}" font-size="11">Wheel controller sees zero step jump</text>

      <rect x="20" y="222" width="168" height="58" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="34" y="246" fill="#f5f5f5" font-family="${SANS}" font-size="12.5" font-weight="600">map</text>
      <text x="34" y="266" fill="#9a9a9a" font-family="${SANS}" font-size="11">Fixed to arena</text>

      <line x1="188" y1="251" x2="274" y2="251" stroke="#f5f5f5" stroke-width="1.5" marker-end="url(#m-arr-w)"/>
      <text x="231" y="241" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="500">Beacon fix</text>
      <text x="231" y="268" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">can jump</text>

      <rect x="276" y="222" width="168" height="58" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="290" y="246" fill="#f5f5f5" font-family="${SANS}" font-size="12.5" font-weight="600">odom</text>
      <text x="290" y="266" fill="#9a9a9a" font-family="${SANS}" font-size="11">Smooth local origin</text>

      <line x1="444" y1="251" x2="530" y2="251" stroke="#9a9a9a" stroke-width="1.4" marker-end="url(#m-arr-g)"/>
      <text x="487" y="241" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="500">Odometry</text>
      <text x="487" y="268" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">continuous</text>

      <rect x="532" y="222" width="168" height="58" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="546" y="246" fill="#f5f5f5" font-family="${SANS}" font-size="12.5" font-weight="600">base_link</text>
      <text x="546" y="266" fill="#9a9a9a" font-family="${SANS}" font-size="11">Rover body</text>
    </svg>
  </div>
  <figcaption class="figure-caption">Placing <code>odom</code> between <code>map</code> and <code>base_link</code> lets discrete beacon updates correct arena drift in <code>map -> odom</code> while short-range controllers steer on the continuous <code>odom -> base_link</code> transform.</figcaption>
</figure>`;
}

export function renderMissionCycleDiagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 260" width="720" height="260" role="img" aria-label="Top-down lunar arena blueprint showing the Start and Berm zone, Obstacle zone with rocks and craters, Excavation zone, and the repeating traverse, dig, haul, and dump cycle.">
      <rect width="720" height="260" fill="#141414"/>
      <defs>
        <marker id="mc-w" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#f5f5f5" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
        <marker id="mc-g" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#9a9a9a" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
      </defs>
      <rect x="24" y="34" width="672" height="196" fill="none" stroke="rgba(255,255,255,0.2)" stroke-width="1.2"/>
      <line x1="224" y1="34" x2="224" y2="230" stroke="rgba(255,255,255,0.16)" stroke-dasharray="4 4"/>
      <line x1="496" y1="34" x2="496" y2="230" stroke="rgba(255,255,255,0.16)" stroke-dasharray="4 4"/>

      <text x="124" y="22" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">START &amp; BERM</text>
      <text x="360" y="22" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">OBSTACLE ZONE</text>
      <text x="596" y="22" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600" letter-spacing="0.06em">EXCAVATION ZONE</text>

      <rect x="52" y="64" width="76" height="52" fill="#1b1b1b" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="90" y="94" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">Start</text>

      <rect x="52" y="152" width="110" height="52" fill="#1b1b1b" stroke="#9a9a9a" stroke-dasharray="4 3"/>
      <text x="107" y="182" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="600">Berm dump</text>

      <circle cx="308" cy="108" r="14" fill="#202020" stroke="#9a9a9a"/>
      <circle cx="412" cy="146" r="16" fill="none" stroke="#9a9a9a" stroke-dasharray="3 3"/>
      <circle cx="352" cy="178" r="11" fill="#202020" stroke="#9a9a9a"/>
      <text x="308" y="136" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10">Rock</text>
      <text x="412" y="176" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10">Crater</text>

      <rect x="530" y="68" width="132" height="128" fill="#1b1b1b" stroke="#f5f5f5" stroke-width="1.2"/>
      <text x="596" y="128" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11" font-weight="600">Regolith dig</text>
      <text x="596" y="146" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Bucket ladder</text>

      <path d="M 128 84 C 240 60, 390 66, 526 106" fill="none" stroke="#f5f5f5" stroke-width="1.7" marker-end="url(#mc-w)"/>
      <text x="342" y="62" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">1. Traverse &amp; dig</text>

      <path d="M 526 164 C 410 218, 280 210, 166 180" fill="none" stroke="#9a9a9a" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#mc-g)"/>
      <text x="352" y="216" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="500">2. Haul &amp; deposit (repeat)</text>
    </svg>
  </div>
  <figcaption class="figure-caption">One excavation cycle: leave the start box, cross the obstacle zone, collect simulant in the excavation zone, haul back across the arena, and deposit onto the berm.</figcaption>
</figure>`;
}

export function renderSerialPacketDiagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 194" width="720" height="194" role="img" aria-label="18-byte DR v1 USB serial drive packet: 2-byte header 0x44 0x52, version 0x01, 1-byte reserved, uint32 sequence counter, int32 left wheel target, int32 right wheel target, and 2-byte CRC-16 at 50 Hz with a 250 ms Teensy watchdog.">
      <rect width="720" height="194" fill="#141414"/>
      <text x="24" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTES 0-1</text>
      <text x="122" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTE 2</text>
      <text x="192" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTE 3</text>
      <text x="262" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTES 4-7</text>
      <text x="380" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTES 8-11</text>
      <text x="498" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTES 12-15</text>
      <text x="616" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="600" letter-spacing="0.04em">BYTES 16-17</text>

      <rect x="24" y="46" width="98" height="72" fill="#1a1a1a" stroke="#f5f5f5" stroke-width="1.3"/>
      <text x="73" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="12" font-weight="600">44 52</text>
      <text x="73" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Header 'DR'</text>

      <rect x="122" y="46" width="70" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="157" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="12" font-weight="600">0x01</text>
      <text x="157" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Ver</text>

      <rect x="192" y="46" width="70" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="227" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">0x00</text>
      <text x="227" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Reserved</text>

      <rect x="262" y="46" width="118" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="321" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">seq (u32)</text>
      <text x="321" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Packet counter</text>

      <rect x="380" y="46" width="118" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="439" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">left (i32)</text>
      <text x="439" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Left wheel</text>

      <rect x="498" y="46" width="118" height="72" fill="#141414" stroke="rgba(255,255,255,0.22)"/>
      <text x="557" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">right (i32)</text>
      <text x="557" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Right wheel</text>

      <rect x="616" y="46" width="80" height="72" fill="#1a1a1a" stroke="#f5f5f5" stroke-width="1.3"/>
      <text x="656" y="78" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="11.5" font-weight="600">CRC-16</text>
      <text x="656" y="99" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Checksum</text>

      <line x1="24" y1="142" x2="696" y2="142" stroke="rgba(255,255,255,0.2)"/>
      <text x="360" y="166" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="11" font-weight="500">18-byte DR v1 packet · USB serial 50 Hz · Teensy 250 ms watchdog</text>
    </svg>
  </div>
  <figcaption class="figure-caption">18-byte <code>DR</code> v1 drive packet streamed over USB serial at 50 Hz from <code>innex_drive_bridge</code> to the Teensy 4.1. Any CRC-16 mismatch drops the frame, and 250 ms of silence disarms all six motors.</figcaption>
</figure>`;
}

export function renderInterfacesLocalisationDiagram() {
  return `
<figure class="tech-figure">
  <div class="figure-frame">
    <svg viewBox="0 0 720 260" width="720" height="260" role="img" aria-label="Dual EKF sensor fusion graph feeding wheel odometry, Ouster IMU, KISS-ICP LiDAR, and AprilTag detections into ekf_local and ekf_global to publish the TF tree.">
      <rect width="720" height="260" fill="#141414"/>
      <defs>
        <marker id="loc-w" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M 1.5 1.5 L 8.5 5 L 1.5 8.5" fill="none" stroke="#f5f5f5" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>
        </marker>
      </defs>
      <g font-family="${SANS}" font-size="11" font-weight="500">
        <rect x="28" y="24" width="176" height="40" fill="#191919" stroke="rgba(255,255,255,0.2)"/>
        <text x="116" y="48" text-anchor="middle" fill="#f5f5f5">/wheel/odom (vx)</text>

        <rect x="28" y="80" width="176" height="40" fill="#191919" stroke="rgba(255,255,255,0.2)"/>
        <text x="116" y="104" text-anchor="middle" fill="#f5f5f5">/ouster/imu (vyaw)</text>

        <rect x="28" y="136" width="176" height="40" fill="#191919" stroke="rgba(255,255,255,0.2)"/>
        <text x="116" y="160" text-anchor="middle" fill="#f5f5f5">kiss_icp (delta)</text>

        <rect x="28" y="192" width="176" height="40" fill="#191919" stroke="#f5f5f5" stroke-dasharray="4 3"/>
        <text x="116" y="216" text-anchor="middle" fill="#f5f5f5">AprilTag (arena pose)</text>
      </g>

      <rect x="276" y="42" width="184" height="72" fill="#141414" stroke="#f5f5f5" stroke-width="1.4"/>
      <text x="368" y="72" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="12" font-weight="600">ekf_local</text>
      <text x="368" y="94" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="11">odom -> base_link (smooth)</text>

      <rect x="276" y="144" width="184" height="72" fill="#141414" stroke="#f5f5f5" stroke-width="1.4"/>
      <text x="368" y="174" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="12" font-weight="600">ekf_global</text>
      <text x="368" y="196" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="11">map -> odom (arena fixed)</text>

      <rect x="524" y="92" width="168" height="76" fill="#191919" stroke="#f5f5f5" stroke-width="1.4"/>
      <text x="608" y="124" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="12" font-weight="600">TF Tree</text>
      <text x="608" y="146" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">map → odom → base_link</text>

      <g stroke="rgba(255,255,255,0.45)" stroke-width="1.2" fill="none" marker-end="url(#loc-w)">
        <path d="M 204 44 L 272 64"/>
        <path d="M 204 44 L 244 44 L 244 162 L 272 162"/>
        <path d="M 204 100 L 272 78"/>
        <path d="M 204 100 L 236 100 L 236 172 L 272 172"/>
        <path d="M 204 156 L 272 96"/>
        <path d="M 204 156 L 272 182"/>
        <path d="M 204 212 L 272 198"/>
        <path d="M 460 78 L 520 116"/>
        <path d="M 460 180 L 520 144"/>
      </g>
    </svg>
  </div>
  <figcaption class="figure-caption">Dual EKF localisation: <code>ekf_local</code> fuses continuous odometry and IMU into <code>odom -> base_link</code>, while <code>ekf_global</code> incorporates discrete AprilTag beacon sightings into <code>map -> odom</code>.</figcaption>
</figure>`;
}

export function renderKalmanMathBlock1() {
  return `
<div class="math-block" role="math" aria-label="weight equals prediction variance divided by prediction variance plus measurement variance">
  <div class="math-row">
    <span>weight =</span>
    <span class="math-frac">
      <span class="math-num">prediction variance</span>
      <span class="math-den">prediction variance + measurement variance</span>
    </span>
  </div>
</div>`;
}

export function renderKalmanMathBlock2() {
  return `
<div class="math-block" role="math" aria-label="weight equals 0.09 divided by 0.09 plus 0.01 equals 0.90; updated position equals 2.00 plus 0.90 times negative 0.40 equals 1.64 metres">
  <div class="math-row">
    <span>weight =</span>
    <span class="math-frac">
      <span class="math-num">0.09</span>
      <span class="math-den">0.09 + 0.01</span>
    </span>
    <span>= <span class="math-accent">0.90</span></span>
  </div>
  <div class="math-row">
    <span>updated position = 2.00 + 0.90 &times; (1.60 &minus; 2.00) = <span class="math-accent">1.64 m</span></span>
  </div>
</div>`;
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
<div class="math-block" role="math" aria-label="nearest level-ground hit equals mount height divided by tan 21.2 degrees equals 0.94 divided by 0.388 equals 2.42 metres">
  <div class="math-row">
    <span>nearest ground hit =</span>
    <span class="math-frac">
      <span class="math-num">0.94 m</span>
      <span class="math-den">tan(21.2&deg;)</span>
    </span>
    <span>= <span class="math-accent">2.42 m</span></span>
  </div>
</div>`;
}
