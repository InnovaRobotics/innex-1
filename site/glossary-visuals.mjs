const SANS = "'Plus Jakarta Sans Variable', -apple-system, BlinkMacSystemFont, sans-serif";

export const GLOSSARY_VISUALS = {
  apriltag: {
    type: "img",
    src: "images/apriltag.png",
    alt: "AprilTag 36h11 visual fiducial marker",
    fit: "contain",
  },

  "bldc-motor": {
    type: "img",
    src: "images/bldc.jpg",
    alt: "Brushless DC motor stator windings",
    credit: '<a href="https://commons.wikimedia.org/wiki/File:Stator_Winding_of_a_BLDC_Motor.jpg">Photo</a>: Medvedev, <a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</a>',
    fit: "cover",
  },

  "e-stop": {
    type: "img",
    src: "images/estop.jpg",
    alt: "Latching red mushroom emergency stop button",
    credit: '<a href="https://commons.wikimedia.org/wiki/File:ABB_MPET4-10R.JPG">Photo</a>: Dmitry G, <a href="https://creativecommons.org/licenses/by-sa/3.0/">CC BY-SA 3.0</a>',
    fit: "cover",
  },

  "point-cloud": {
    type: "img",
    src: "images/point-cloud.jpg",
    alt: "3D LiDAR point cloud captured by an Ouster OS1",
    credit: '<a href="https://commons.wikimedia.org/wiki/File:Ouster_OS1-64_lidar_point_cloud_of_intersection_of_Folsom_and_Dore_St,_San_Francisco.png">Image</a>: Daniel L. Lu, <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>',
    fit: "cover",
  },

  lidar: {
    type: "img",
    src: "images/ouster-os1.png",
    alt: "Ouster OS1-128 LiDAR sensor",
    fit: "cover",
  },

  costmap: {
    type: "img",
    src: "images/diagram-costmap-inflation.jpg",
    alt: "2D occupancy costmap inflation diagram",
    fit: "cover",
  },

  ekf: {
    type: "img",
    src: "images/diagram-kalman-fusion.jpg",
    alt: "Variance-weighted Kalman filter fusion diagram",
    fit: "cover",
  },

  icp: {
    type: "img",
    src: "docs/images/scan-matching.svg",
    alt: "A new scan at an angle to the mapped walls, then lined up with them",
    fit: "contain",
  },

  "lidar-odometry": {
    type: "img",
    src: "docs/images/scan-matching.svg",
    alt: "A new scan at an angle to the mapped walls, then lined up with them",
    fit: "contain",
  },

  covariance: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <line x1="36" y1="84" x2="216" y2="84" stroke="rgba(255,255,255,0.18)" stroke-width="1"/>
    <line x1="36" y1="84" x2="36" y2="20" stroke="rgba(255,255,255,0.18)" stroke-width="1"/>
    <g transform="translate(126, 52) rotate(-22)">
      <ellipse cx="0" cy="0" rx="56" ry="24" fill="none" stroke="#9a9a9a" stroke-width="1" stroke-dasharray="4 3"/>
      <ellipse cx="0" cy="0" rx="30" ry="13" fill="rgba(255,255,255,0.08)" stroke="#f5f5f5" stroke-width="1.5"/>
      <circle cx="0" cy="0" r="2.8" fill="#f5f5f5"/>
    </g>
    <text x="230" y="46" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">1σ confidence</text>
    <text x="230" y="64" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">2σ outer bound</text>
  </svg>`,

  encoder: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <text x="20" y="37" fill="#9a9a9a" font-family="${SANS}" font-size="10.5" font-weight="600">Ch A</text>
    <path d="M 60 42 L 84 42 L 84 20 L 124 20 L 124 42 L 164 42 L 164 20 L 204 20 L 204 42 L 244 42 L 244 20 L 284 20 L 284 42 L 310 42" fill="none" stroke="#9a9a9a" stroke-width="1.4"/>
    <text x="20" y="79" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">Ch B</text>
    <path d="M 60 84 L 104 84 L 104 62 L 144 62 L 144 84 L 184 84 L 184 62 L 224 62 L 224 84 L 264 84 L 264 62 L 304 62 L 304 84 L 310 84" fill="none" stroke="#f5f5f5" stroke-width="1.6"/>
    <line x1="84" y1="16" x2="84" y2="92" stroke="rgba(255,255,255,0.22)" stroke-dasharray="2 2"/>
    <line x1="104" y1="16" x2="104" y2="92" stroke="rgba(255,255,255,0.45)" stroke-dasharray="2 2"/>
    <text x="94" y="13" text-anchor="middle" fill="#9a9a9a" font-family="${SANS}" font-size="9.5" font-weight="500">90°</text>
  </svg>`,

  frame: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <rect x="82" y="42" width="76" height="40" fill="none" stroke="rgba(255,255,255,0.22)" stroke-dasharray="4 3"/>
    <line x1="120" y1="62" x2="120" y2="18" stroke="#9a9a9a" stroke-width="1.4"/>
    <text x="128" y="24" fill="#9a9a9a" font-family="${SANS}" font-size="10.5" font-weight="600">+Z up</text>
    <line x1="120" y1="62" x2="74" y2="86" stroke="#d6d6d6" stroke-width="1.4"/>
    <text x="32" y="94" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="600">+Y left</text>
    <line x1="120" y1="62" x2="206" y2="62" stroke="#f5f5f5" stroke-width="1.8"/>
    <text x="214" y="66" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">+X fwd</text>
    <circle cx="120" cy="62" r="3" fill="#f5f5f5"/>
  </svg>`,

  imu: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <polygon points="140,46 174,34 202,48 168,60" fill="#1d1d1d" stroke="#f5f5f5" stroke-width="1.3"/>
    <polygon points="140,46 168,60 168,74 140,60" fill="#141414" stroke="#9a9a9a" stroke-width="1.2"/>
    <polygon points="168,60 202,48 202,62 168,74" fill="#181818" stroke="#9a9a9a" stroke-width="1.2"/>
    <line x1="171" y1="14" x2="171" y2="47" stroke="#f5f5f5" stroke-width="1.4"/>
    <path d="M 154 24 A 20 8 0 1 1 187 26" fill="none" stroke="#f5f5f5" stroke-width="1.5"/>
    <text x="200" y="27" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">Yaw (gyro)</text>
    <line x1="192" y1="62" x2="234" y2="78" stroke="#9a9a9a" stroke-width="1.2"/>
    <line x1="148" y1="64" x2="104" y2="80" stroke="#9a9a9a" stroke-width="1.2"/>
    <text x="58" y="86" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="500">Pitch</text>
    <text x="242" y="84" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="500">Roll</text>
  </svg>`,

  pose: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <line x1="44" y1="86" x2="216" y2="86" stroke="rgba(255,255,255,0.22)"/>
    <line x1="44" y1="86" x2="44" y2="18" stroke="rgba(255,255,255,0.22)"/>
    <line x1="142" y1="86" x2="142" y2="48" stroke="#9a9a9a" stroke-dasharray="3 3"/>
    <line x1="44" y1="48" x2="142" y2="48" stroke="#9a9a9a" stroke-dasharray="3 3"/>
    <line x1="142" y1="48" x2="182" y2="24" stroke="#f5f5f5" stroke-width="1.8"/>
    <circle cx="142" cy="48" r="3.2" fill="#f5f5f5"/>
    <text x="224" y="44" fill="#d6d6d6" font-family="${SANS}" font-size="10.5" font-weight="600">(x, y) position</text>
    <text x="224" y="62" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">θ heading</text>
  </svg>`,

  "skid-steer": `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <g transform="translate(116, 54)">
      <rect x="-26" y="-18" width="52" height="36" fill="#1b1b1b" stroke="#f5f5f5" stroke-width="1.3"/>
      <rect x="-24" y="-24" width="12" height="4" fill="#9a9a9a"/>
      <rect x="-6" y="-24" width="12" height="4" fill="#9a9a9a"/>
      <rect x="12" y="-24" width="12" height="4" fill="#9a9a9a"/>
      <rect x="-24" y="20" width="12" height="4" fill="#f5f5f5"/>
      <rect x="-6" y="20" width="12" height="4" fill="#f5f5f5"/>
      <rect x="12" y="20" width="12" height="4" fill="#f5f5f5"/>
      <line x1="-22" y1="32" x2="32" y2="32" stroke="#f5f5f5" stroke-width="1.6"/>
      <path d="M 28 0 Q 52 -2 62 -24" fill="none" stroke="#f5f5f5" stroke-width="1.5" stroke-dasharray="3 3"/>
    </g>
    <text x="208" y="46" fill="#f5f5f5" font-family="${SANS}" font-size="10.5" font-weight="600">Right faster</text>
    <text x="208" y="64" fill="#9a9a9a" font-family="${SANS}" font-size="10.5">Turns rover left</text>
  </svg>`,

  watchdog: `<svg viewBox="0 0 340 108" aria-hidden="true">
    <rect width="340" height="108" fill="#141414"/>
    <text x="18" y="34" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600">In</text>
    <g stroke="#f5f5f5" stroke-width="1.5">
      <line x1="66" y1="38" x2="66" y2="20"/><line x1="94" y1="38" x2="94" y2="20"/>
      <line x1="122" y1="38" x2="122" y2="20"/><line x1="150" y1="38" x2="150" y2="20"/>
    </g>
    <line x1="60" y1="38" x2="314" y2="38" stroke="rgba(255,255,255,0.16)"/>
    <line x1="150" y1="16" x2="150" y2="92" stroke="rgba(255,255,255,0.22)" stroke-dasharray="2 3"/>
    <line x1="236" y1="16" x2="236" y2="92" stroke="#f5f5f5" stroke-dasharray="3 3"/>
    <text x="193" y="29" text-anchor="middle" fill="#d6d6d6" font-family="${SANS}" font-size="10" font-weight="500">250 ms</text>
    <text x="18" y="76" fill="#9a9a9a" font-family="${SANS}" font-size="10" font-weight="600">Out</text>
    <path d="M 60 62 L 236 62 L 236 84 L 314 84" fill="none" stroke="#f5f5f5" stroke-width="1.8"/>
    <text x="276" y="77" text-anchor="middle" fill="#f5f5f5" font-family="${SANS}" font-size="10" font-weight="600">Stop (0)</text>
  </svg>`,
};
