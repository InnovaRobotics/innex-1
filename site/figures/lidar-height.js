// Adds a height slider to docs/images/lidar-height.svg.
// Without JavaScript the reader still gets the figure at the real height.
for (const figure of document.querySelectorAll('[data-figure="lidar-height"]')) {
  const PIXELS_PER_METRE = 160;
  const SENSOR_X = 240;
  const GROUND_Y = 245;
  const RIGHT_EDGE = 760;
  const SLOPE = Math.tan((21.2 * Math.PI) / 180); // lowest beam, below level

  const part = (name) => figure.querySelector(`[data-part="${name}"]`);
  const set = (name, attributes) => {
    for (const [key, value] of Object.entries(attributes)) part(name).setAttribute(key, value);
  };

  const controls = document.createElement("div");
  controls.className = "figure-controls";
  controls.innerHTML = `
    <label>LiDAR height
      <input type="range" min="0.5" max="0.9" step="0.05" value="0.7">
    </label>
    <output aria-live="polite"></output>`;
  figure.querySelector(".figure-frame").after(controls);
  const slider = controls.querySelector("input");

  function draw() {
    const height = Number(slider.value);
    const distance = height / SLOPE;
    const y = GROUND_Y - height * PIXELS_PER_METRE;
    const hitX = SENSOR_X + distance * PIXELS_PER_METRE;
    const topY = y - (RIGHT_EDGE - SENSOR_X) * SLOPE;
    const heightText = `${height.toFixed(2)} m`;
    const distanceText = `${distance.toFixed(2)} m`;

    set("scanned", { d: `M${SENSOR_X} ${y}L${RIGHT_EDGE} ${topY}V${GROUND_Y}H${hitX}Z` });
    set("gap", { d: `M${SENSOR_X} ${y}L${hitX} ${GROUND_Y}H${SENSOR_X}Z` });
    set("top-beam", { d: `M${SENSOR_X} ${y}L${RIGHT_EDGE} ${topY}` });
    set("beam", { d: `M${SENSOR_X} ${y}L${hitX} ${GROUND_Y}` });
    set("height", { d: `M${SENSOR_X} ${y}V${GROUND_Y}` });
    set("hit", { cx: hitX });
    set("sensor", { y: y - 6 });
    set("sensor-label", { y: y - 16 });
    set("height-label", { y: (y + GROUND_Y) / 2 + 8 });
    set("distance", { d: `M${SENSOR_X} 258v12M${SENSOR_X} 264H${hitX}M${hitX} 258v12` });
    set("distance-label", { x: (SENSOR_X + hitX) / 2 });
    set("hit-label", { x: hitX + 14 });
    part("height-label").textContent = heightText;
    part("distance-label").textContent = distanceText;
    slider.setAttribute("aria-valuetext", heightText);
    controls.querySelector("output").textContent = `${heightText} up, first ground hit ${distanceText} away`;
  }

  slider.addEventListener("input", draw);
  draw();
}
