import * as THREE from "three";

export type TrenchMode = "open_trench" | "cutaway" | "xray";

export interface EarthTextures {
  earthMap: THREE.CanvasTexture;
  earthBump: THREE.CanvasTexture;
  strataMap: THREE.CanvasTexture;
  sandMap: THREE.CanvasTexture;
}

export interface TerrainSamplePoint {
  kp_m: number;
  groundY: number;
  pipeY: number;
  ground_elev_m: number;
  pipe_elev_m: number;
  x: number;
  z: number;
}

function hash2D(ix: number, iy: number): number {
  const n = Math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123;
  return n - Math.floor(n);
}

function smoothNoise(x: number, y: number): number {
  const ix = Math.floor(x);
  const iy = Math.floor(y);
  const fx = x - ix;
  const fy = y - iy;
  const ux = fx * fx * (3 - 2 * fx);
  const uy = fy * fy * (3 - 2 * fy);
  const a = hash2D(ix, iy);
  const b = hash2D(ix + 1, iy);
  const c = hash2D(ix, iy + 1);
  const d = hash2D(ix + 1, iy + 1);
  return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy;
}

function fbm(x: number, y: number, octaves = 4): number {
  let val = 0;
  let amp = 0.5;
  let freq = 1.0;
  for (let i = 0; i < octaves; i += 1) {
    val += amp * smoothNoise(x * freq, y * freq);
    freq *= 2.02;
    amp *= 0.5;
  }
  return val;
}

export function computeTrenchLevels(
  groundY: number,
  rawPipeY: number,
  pipeRadius = 0.16,
  isTrueScale = false,
) {
  if (isTrueScale) {
    const bedding = Math.max(0.05, pipeRadius * 0.35);
    const seatedPipeY = rawPipeY;
    const bedTopY = seatedPipeY - pipeRadius;
    const floorY = bedTopY - bedding;
    const coverTopY = Math.max(groundY, seatedPipeY + pipeRadius * 1.85);
    return { floorY, bedTopY, seatedPipeY, trenchDepth: coverTopY - floorY };
  }
  const bedding = Math.max(0.05, pipeRadius * 0.35);
  const seatedPipeY = rawPipeY;
  const bedTopY = seatedPipeY - pipeRadius;
  const floorY = bedTopY - bedding;
  const effectiveGroundY = Math.max(groundY, seatedPipeY + pipeRadius * 1.85);
  return { floorY, bedTopY, seatedPipeY, trenchDepth: effectiveGroundY - floorY };
}

export function createEarthTextures(horizontalScale = 1.0): EarthTextures | null {
  if (typeof document === "undefined") return null;
  const size = 256;

  const albedoCanvas = document.createElement("canvas");
  albedoCanvas.width = size;
  albedoCanvas.height = size;
  const aCtx = albedoCanvas.getContext("2d");

  const bumpCanvas = document.createElement("canvas");
  bumpCanvas.width = size;
  bumpCanvas.height = size;
  const bCtx = bumpCanvas.getContext("2d");

  const strataCanvas = document.createElement("canvas");
  strataCanvas.width = 256;
  strataCanvas.height = 256;
  const sCtx = strataCanvas.getContext("2d");

  const sandCanvas = document.createElement("canvas");
  sandCanvas.width = 128;
  sandCanvas.height = 128;
  const sdCtx = sandCanvas.getContext("2d");

  if (!aCtx || !bCtx || !sCtx || !sdCtx) return null;

  const aImg = aCtx.createImageData(size, size);
  const bImg = bCtx.createImageData(size, size);
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const n = fbm((x / size) * 14, (y / size) * 14, 4);
      const grain = hash2D(x * 1.7, y * 1.3);
      const shade = Math.round(188 + (n - 0.5) * 68 + (grain - 0.5) * 30);
      const cVal = Math.max(130, Math.min(250, shade));
      const idx = (y * size + x) * 4;
      aImg.data[idx] = cVal;
      aImg.data[idx + 1] = cVal;
      aImg.data[idx + 2] = Math.max(120, cVal - 6);
      aImg.data[idx + 3] = 255;

      const bVal = Math.max(0, Math.min(255, Math.round(n * 200 + grain * 55)));
      bImg.data[idx] = bVal;
      bImg.data[idx + 1] = bVal;
      bImg.data[idx + 2] = bVal;
      bImg.data[idx + 3] = 255;
    }
  }
  aCtx.putImageData(aImg, 0, 0);
  bCtx.putImageData(bImg, 0, 0);

  const earthMap = new THREE.CanvasTexture(albedoCanvas);
  earthMap.wrapS = THREE.RepeatWrapping;
  earthMap.wrapT = THREE.RepeatWrapping;
  earthMap.repeat.set(Math.max(1, Math.round(16 * horizontalScale)), 6);
  earthMap.colorSpace = THREE.SRGBColorSpace;

  const earthBump = new THREE.CanvasTexture(bumpCanvas);
  earthBump.wrapS = THREE.RepeatWrapping;
  earthBump.wrapT = THREE.RepeatWrapping;
  earthBump.repeat.set(Math.max(1, Math.round(16 * horizontalScale)), 6);

  const sImg = sCtx.createImageData(256, 256);
  for (let y = 0; y < 256; y += 1) {
    const v = y / 255;
    for (let x = 0; x < 256; x += 1) {
      const wave = fbm((x / 256) * 7, (y / 256) * 9, 3);
      const grain = (hash2D(x * 2.3, y * 1.9) - 0.5) * 26;
      const pebble = hash2D(Math.floor(x / 3), Math.floor(y / 3)) > 0.9 ? -28 : 0;
      const depth = v + (wave - 0.5) * 0.055;

      let r = 76;
      let g = 82;
      let b = 90;
      if (depth < 0.16) {
        r = 74;
        g = 56;
        b = 36;
      } else if (depth < 0.185) {
        r = 46;
        g = 34;
        b = 22;
      } else if (depth < 0.44) {
        r = 172;
        g = 104;
        b = 62;
      } else if (depth < 0.465) {
        r = 108;
        g = 66;
        b = 40;
      } else if (depth < 0.7) {
        r = 202;
        g = 176;
        b = 128;
      } else if (depth < 0.725) {
        r = 120;
        g = 108;
        b = 84;
      }
      const idx = (y * 256 + x) * 4;
      sImg.data[idx] = Math.max(0, Math.min(255, Math.round(r + grain + pebble)));
      sImg.data[idx + 1] = Math.max(0, Math.min(255, Math.round(g + grain + pebble)));
      sImg.data[idx + 2] = Math.max(0, Math.min(255, Math.round(b + grain + pebble)));
      sImg.data[idx + 3] = 255;
    }
  }
  sCtx.putImageData(sImg, 0, 0);
  const strataMap = new THREE.CanvasTexture(strataCanvas);
  strataMap.wrapS = THREE.RepeatWrapping;
  strataMap.wrapT = THREE.ClampToEdgeWrapping;
  strataMap.repeat.set(Math.max(1, Math.round(10 * horizontalScale)), 1);
  strataMap.colorSpace = THREE.SRGBColorSpace;

  const sdImg = sdCtx.createImageData(128, 128);
  for (let y = 0; y < 128; y += 1) {
    for (let x = 0; x < 128; x += 1) {
      const gr = (hash2D(x * 3.1, y * 2.7) - 0.5) * 28;
      const idx = (y * 128 + x) * 4;
      sdImg.data[idx] = Math.min(255, Math.round(224 + gr));
      sdImg.data[idx + 1] = Math.min(255, Math.round(196 + gr));
      sdImg.data[idx + 2] = Math.min(255, Math.round(138 + gr));
      sdImg.data[idx + 3] = 255;
    }
  }
  sdCtx.putImageData(sdImg, 0, 0);
  const sandMap = new THREE.CanvasTexture(sandCanvas);
  sandMap.wrapS = THREE.RepeatWrapping;
  sandMap.wrapT = THREE.RepeatWrapping;
  sandMap.repeat.set(Math.max(1, Math.round(24 * horizontalScale)), 2);
  sandMap.colorSpace = THREE.SRGBColorSpace;

  return { earthMap, earthBump, strataMap, sandMap };
}

export function disposeEarthTextures(textures: EarthTextures | null): void {
  if (!textures) return;
  textures.earthMap.dispose();
  textures.earthBump.dispose();
  textures.strataMap.dispose();
  textures.sandMap.dispose();
}

function lateralOffset(
  kp: number,
  zOff: number,
  spanKp: number,
  crossingKps: number[],
  rowEdge: number,
  outerWing: number,
  unitScale: number,
): number {
  const absZ = Math.abs(zOff);
  const safeEdge = rowEdge + 0.15 * unitScale;
  if (absZ <= safeEdge) return 0;
  const wingFactor = Math.min(1.0, (absZ - safeEdge) / Math.max(outerWing - safeEdge, 0.5));
  let flatten = 1.0;
  const safeHalf = Math.max(spanKp * 0.015, 60.0);
  for (let i = 0; i < crossingKps.length; i += 1) {
    const d = Math.abs(kp - crossingKps[i]);
    if (d < safeHalf) {
      flatten = Math.min(flatten, d / safeHalf);
    }
  }
  const n = fbm((kp / Math.max(spanKp, 1)) * 9.0 + 3.1, zOff * 0.4 + 7.4, 3);
  return (n - 0.45) * 0.9 * unitScale * wingFactor * flatten;
}

function computeStationColor(
  elevNorm: number,
  slopeVal: number,
  role: "trench_floor" | "backfill" | "row" | "natural",
): THREE.Color {
  const c = new THREE.Color();
  if (role === "trench_floor") {
    c.setRGB(0.56, 0.47, 0.36);
    return c;
  }
  if (role === "backfill") {
    c.setRGB(0.66, 0.54, 0.39);
    return c;
  }
  if (role === "row") {
    c.setRGB(0.68, 0.59, 0.45);
    return c;
  }
  const valley = new THREE.Color(0x52753f);
  const midEarth = new THREE.Color(0x8e7951);
  const rock = new THREE.Color(0x7c7e7b);
  if (slopeVal > 0.45) {
    c.copy(midEarth).lerp(rock, Math.min(1, (slopeVal - 0.45) * 1.8));
  } else if (elevNorm < 0.55) {
    c.copy(valley).lerp(midEarth, elevNorm / 0.55);
  } else {
    c.copy(midEarth).lerp(rock, (elevNorm - 0.55) / 0.45);
  }
  return c;
}

type CoordPair = [[number, number, number], [number, number, number]];

function buildStripMesh(
  stationCount: number,
  getCoords: (i: number) => CoordPair,
  material: THREE.Material,
  disposables: THREE.BufferGeometry[],
  receiveShadow = false,
): THREE.Mesh {
  const pos: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];
  for (let i = 0; i < stationCount; i += 1) {
    const u = i / Math.max(stationCount - 1, 1);
    const [p0, p1] = getCoords(i);
    pos.push(p0[0], p0[1], p0[2], p1[0], p1[1], p1[2]);
    uv.push(u, 0, u, 1);
    if (i < stationCount - 1) {
      const a = i * 2;
      idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
  geo.setIndex(idx);
  geo.computeVertexNormals();
  disposables.push(geo);
  const mesh = new THREE.Mesh(geo, material);
  mesh.receiveShadow = receiveShadow;
  return mesh;
}

export function buildTerrainAndTrench({
  sampledPoints,
  pipeRadius,
  minElev,
  maxElev,
  spanKp,
  corridorHalfWidth,
  trenchMode,
  textures,
  crossingKps = [],
  isTrueScale = false,
  isCurved = false,
}: {
  sampledPoints: TerrainSamplePoint[];
  pipeRadius: number;
  minElev: number;
  maxElev: number;
  spanKp: number;
  corridorHalfWidth: number;
  trenchMode: TrenchMode;
  textures: EarthTextures | null;
  crossingKps?: number[];
  isTrueScale?: boolean;
  isCurved?: boolean;
}): {
  group: THREE.Group;
  dispose: () => void;
} {
  const group = new THREE.Group();
  const geos: THREE.BufferGeometry[] = [];
  const mats: THREE.Material[] = [];

  const nStations = sampledPoints.length;
  if (nStations < 2) {
    return {
      group,
      dispose: () => {},
    };
  }

  const elevSpan = Math.max(maxElev - minElev, 1.0);
  const isTransparent = trenchMode === "xray";
  const isCutaway = trenchMode === "cutaway";
  const unitScale = clampScale(corridorHalfWidth / 7.0);

  const floorHalf = Math.max(pipeRadius * 1.85, 0.24 * unitScale);
  const topHalf = Math.max(pipeRadius * 3.6, 0.58 * unitScale);
  const rowEdge = Math.max(topHalf + 1.0 * unitScale, corridorHalfWidth * 0.34);
  const midWing = corridorHalfWidth * (isCurved ? 0.64 : 0.68);
  const outerWing = corridorHalfWidth;
  const sandHalfW = Math.max(pipeRadius * 1.55, 0.2 * unitScale);
  const cutEdge = 0.015;

  const worldRaw = sampledPoints.map((pt, idx) => {
    const levels = computeTrenchLevels(pt.groundY, pt.pipeY, pipeRadius, isTrueScale);
    const prevPt = sampledPoints[Math.max(0, idx - 1)];
    const nextPt = sampledPoints[Math.min(nStations - 1, idx + 1)];
    const dKp = Math.max(Math.abs(nextPt.kp_m - prevPt.kp_m), 1.0);
    const slopeVal = Math.abs(nextPt.ground_elev_m - prevPt.ground_elev_m) / dKp;

    return {
      kp: pt.kp_m,
      x: pt.x,
      z: pt.z,
      groundY: pt.groundY,
      floorY: levels.floorY,
      bedTopY: levels.bedTopY,
      seatedPipeY: levels.seatedPipeY,
      elevNorm: (pt.ground_elev_m - minElev) / elevSpan,
      slopeVal,
    };
  });

  const stationWorld = worldRaw.map((st, idx) => {
    const prev = worldRaw[Math.max(0, idx - 1)];
    const next = worldRaw[Math.min(nStations - 1, idx + 1)];
    const dx = next.x - prev.x;
    const dz = next.z - prev.z;
    const len = Math.hypot(dx, dz);
    const tx = len > 1e-6 ? dx / len : 1.0;
    const tz = len > 1e-6 ? dz / len : 0.0;

    let maxInnerLeft = outerWing;
    let maxInnerRight = outerWing;
    if (isCurved && idx > 0 && idx < nStations - 1) {
      const d1x = st.x - prev.x;
      const d1z = st.z - prev.z;
      const d2x = next.x - st.x;
      const d2z = next.z - st.z;
      const l1 = Math.hypot(d1x, d1z);
      const l2 = Math.hypot(d2x, d2z);
      if (l1 > 1e-4 && l2 > 1e-4) {
        const cross = (d1x / l1) * (d2z / l2) - (d1z / l1) * (d2x / l2);
        const absAngle = Math.asin(Math.min(1.0, Math.abs(cross)));
        if (absAngle > 0.005) {
          const approxR = (0.5 * (l1 + l2)) / absAngle;
          const safeLim = Math.max(topHalf + 0.35, approxR * 0.82);
          if (cross > 0) maxInnerRight = Math.min(outerWing, safeLim);
          else maxInnerLeft = Math.min(outerWing, safeLim);
        }
      }
    }

    return {
      ...st,
      tx,
      tz,
      nx: -tz,
      nz: tx,
      maxInnerLeft,
      maxInnerRight,
    };
  });

  const ptAt = (st: (typeof stationWorld)[number], zOff: number, y: number): [number, number, number] => {
    const cz = zOff < 0 ? Math.max(zOff, -st.maxInnerLeft) : Math.min(zOff, st.maxInnerRight);
    return [st.x + st.nx * cz, y, st.z + st.nz * cz];
  };

  const baseSkirtY = Math.min(...stationWorld.map((s) => s.floorY)) - 1.15 * unitScale;

  const terrainMat = new THREE.MeshStandardMaterial({
    map: textures?.earthMap ?? null,
    bumpMap: textures?.earthBump ?? null,
    bumpScale: 0.08 * unitScale,
    vertexColors: true,
    roughness: 0.88,
    metalness: 0.04,
    transparent: isTransparent,
    opacity: isTransparent ? 0.36 : 1.0,
    side: THREE.DoubleSide,
  });
  mats.push(terrainMat);

  const strataMat = new THREE.MeshStandardMaterial({
    map: textures?.strataMap ?? null,
    color: textures?.strataMap ? 0xffffff : 0x8b6747,
    roughness: 0.9,
    metalness: 0.02,
    transparent: isTransparent,
    opacity: isTransparent ? 0.45 : 1.0,
    side: THREE.DoubleSide,
  });
  mats.push(strataMat);

  const buildWing = (
    zCols: number[],
    roleFn: (zOff: number) => "trench_floor" | "backfill" | "row" | "natural",
  ) => {
    const nC = zCols.length;
    const pos: number[] = [];
    const col: number[] = [];
    const uv: number[] = [];
    const idx: number[] = [];
    stationWorld.forEach((st, i) => {
      const u = i / Math.max(nStations - 1, 1);
      zCols.forEach((zOff, j) => {
        const role = roleFn(zOff);
        const y =
          role === "trench_floor"
            ? st.floorY
            : st.groundY +
              lateralOffset(st.kp, zOff, spanKp, crossingKps, rowEdge, outerWing, unitScale) +
              (Math.abs(zOff) <= rowEdge + 0.15 ? 0.008 : 0);
        const [wx, wy, wz] = ptAt(st, zOff, y);
        pos.push(wx, wy, wz);
        const c = computeStationColor(st.elevNorm, st.slopeVal, role);
        col.push(c.r, c.g, c.b);
        uv.push(u, j / Math.max(nC - 1, 1));
      });
    });
    for (let i = 0; i < nStations - 1; i += 1) {
      for (let j = 0; j < nC - 1; j += 1) {
        const a = i * nC + j;
        const b = a + 1;
        const c = (i + 1) * nC + j;
        const d = c + 1;
        idx.push(a, b, c, b, d, c);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    geo.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
    geo.setIndex(idx);
    geo.computeVertexNormals();
    geos.push(geo);
    const m = new THREE.Mesh(geo, terrainMat);
    m.receiveShadow = !isTransparent;
    return m;
  };

  if (isCutaway) {
    group.add(
      buildStripMesh(
        nStations,
        (i) => {
          const st = stationWorld[i];
          return [ptAt(st, cutEdge, st.groundY), ptAt(st, cutEdge, baseSkirtY)];
        },
        strataMat,
        geos,
        !isTransparent,
      ),
    );

    group.add(
      buildWing([cutEdge, floorHalf, topHalf, rowEdge, midWing, outerWing], (zOff) =>
        zOff <= topHalf + 0.04 ? "backfill" : zOff <= rowEdge + 0.15 ? "row" : "natural",
      ),
    );
  } else {
    group.add(
      buildWing([-outerWing, -midWing, -rowEdge, -topHalf], (zOff) =>
        Math.abs(zOff) <= rowEdge + 0.15 ? "row" : "natural",
      ),
    );
    group.add(
      buildStripMesh(
        nStations,
        (i) => {
          const st = stationWorld[i];
          return [ptAt(st, -topHalf, st.groundY), ptAt(st, -floorHalf, st.floorY)];
        },
        strataMat,
        geos,
        !isTransparent,
      ),
    );
    group.add(buildWing([-floorHalf, 0.0, floorHalf], () => "trench_floor"));
    group.add(
      buildStripMesh(
        nStations,
        (i) => {
          const st = stationWorld[i];
          return [ptAt(st, topHalf, st.groundY), ptAt(st, floorHalf, st.floorY)];
        },
        strataMat,
        geos,
        !isTransparent,
      ),
    );
    group.add(
      buildWing([topHalf, rowEdge, midWing, outerWing], (zOff) =>
        Math.abs(zOff) <= rowEdge + 0.15 ? "row" : "natural",
      ),
    );
  }

  const sandMat = new THREE.MeshStandardMaterial({
    map: textures?.sandMap ?? null,
    color: textures?.sandMap ? 0xffffff : 0xe0c48a,
    roughness: 0.95,
    metalness: 0.0,
    transparent: isTransparent,
    opacity: isTransparent ? 0.55 : 1.0,
    side: THREE.DoubleSide,
  });
  mats.push(sandMat);
  group.add(
    buildStripMesh(
      nStations,
      (i) => {
        const st = stationWorld[i];
        return [
          ptAt(st, isCutaway ? cutEdge : -sandHalfW, st.bedTopY),
          ptAt(st, sandHalfW, st.bedTopY),
        ];
      },
      sandMat,
      geos,
      !isTransparent,
    ),
  );

  if (isCutaway) {
    const tapeMat = new THREE.MeshStandardMaterial({
      color: 0xfacc15,
      roughness: 0.45,
      side: THREE.DoubleSide,
    });
    mats.push(tapeMat);
    group.add(
      buildStripMesh(
        nStations,
        (i) => {
          const st = stationWorld[i];
          const yInner = Math.min(st.groundY - 0.12, st.seatedPipeY + pipeRadius + 0.18);
          const yOuter = Math.min(st.groundY - 0.04, yInner + 0.09);
          const t0 = cutEdge + 0.015;
          const t1 = Math.max(t0 + 0.14, 0.22 * unitScale);
          return [ptAt(st, t0, yInner), ptAt(st, t1, yOuter)];
        },
        tapeMat,
        geos,
        false,
      ),
    );
  }

  if (!isTransparent) {
    const skirtZList = isCutaway ? [outerWing] : [-outerWing, outerWing];
    for (const zEdge of skirtZList) {
      group.add(
        buildStripMesh(
          nStations,
          (i) => {
            const st = stationWorld[i];
            const topY =
              st.groundY +
              lateralOffset(st.kp, zEdge, spanKp, crossingKps, rowEdge, outerWing, unitScale);
            return [ptAt(st, zEdge, topY), ptAt(st, zEdge, baseSkirtY)];
          },
          strataMat,
          geos,
          false,
        ),
      );
    }

    const endProfileZ = isCutaway
      ? [cutEdge, floorHalf, topHalf, rowEdge, midWing, outerWing]
      : [-outerWing, -midWing, -rowEdge, -topHalf, -floorHalf, floorHalf, topHalf, rowEdge, midWing, outerWing];

    for (const stIdx of [0, nStations - 1]) {
      const st = stationWorld[stIdx];
      const ePos: number[] = [];
      const eUv: number[] = [];
      const eIdx: number[] = [];
      endProfileZ.forEach((zOff, j) => {
        let topY =
          st.groundY +
          lateralOffset(st.kp, zOff, spanKp, crossingKps, rowEdge, outerWing, unitScale);
        if (!isCutaway && Math.abs(zOff) <= floorHalf + 0.02) topY = st.floorY;
        const u = j / (endProfileZ.length - 1);
        const [wx1, wy1, wz1] = ptAt(st, zOff, topY);
        const [wx2, wy2, wz2] = ptAt(st, zOff, baseSkirtY);
        ePos.push(wx1, wy1, wz1, wx2, wy2, wz2);
        eUv.push(u, 0, u, 1);
        if (j < endProfileZ.length - 1) {
          const a = j * 2;
          eIdx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2);
        }
      });
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(ePos, 3));
      g.setAttribute("uv", new THREE.Float32BufferAttribute(eUv, 2));
      g.setIndex(eIdx);
      g.computeVertexNormals();
      geos.push(g);
      group.add(new THREE.Mesh(g, strataMat));
    }
  }

  return {
    group,
    dispose: () => {
      geos.forEach((g) => g.dispose());
      mats.forEach((m) => m.dispose());
    },
  };
}

function clampScale(s: number): number {
  return Math.min(2.0, Math.max(0.55, s));
}
