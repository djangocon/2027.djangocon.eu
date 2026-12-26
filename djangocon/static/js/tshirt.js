/*
 * The T-shirt viewer of /information/tshirts/: a shirt to turn around, in plain WebGL 2.
 *
 * The shirt is a formula (`shirt()` below) turned into a mesh when the page
 * loads, so there is no 3D model or library to download. The prints are the
 * images the template names. Without WebGL 2, or without this script, the page
 * shows those images flat.
 */
(() => {
  const root = document.querySelector('[data-tshirt]');
  if (!root) return;
  const canvas = root.querySelector('[data-tshirt-canvas]');
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
  if (!gl) return;

  // --- The shape ---------------------------------------------------------
  // Units: the chest is about 1.06 wide. x to the wearer's left, y up, z to the front.
  const CLOTH = '0.106, 0.106, 0.118'; // Its colour, #1b1b1e.
  const HEM = -0.92;
  const SLEEVE = { x: 0.4, y: 0.29, dx: 0.8, dy: -0.6, length: 0.44 };

  const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
  const smoothMin = (a, b, k) => {
    const h = Math.max(k - Math.abs(a - b), 0) / k;
    return Math.min(a, b) - (h * h * k) / 4;
  };
  const smoothMax = (a, b, k) => -smoothMin(-a, -b, k);

  /** The distance to the shirt's surface, roughly; negative inside. The openings are cut later, in the shader. */
  const shirt = (x, y, z) => {
    const ax = Math.abs(x);
    const low = clamp((0.2 - y) / 1, 0, 1);

    // Folds: the cloth hangs in soft waves towards the hem, and pulls at the armpits.
    const angle = Math.atan2(z * 1.9, x);
    const hang = 0.013 * low * low * (Math.sin(angle * 7 + 1.1 + y * 1.2) + 0.6 * Math.sin(angle * 11 - 0.4 - y * 2));
    const pull = Math.exp(-((ax - 0.46) ** 2 + (y - 0.02) ** 2) * 14);
    const armpit = 0.012 * pull * Math.sin((ax * 0.75 + y) * 30 + (z > 0 ? 0 : 1.7));

    const w = 0.525 - 0.03 * Math.sin(clamp((y - HEM) / 1.2, 0, 1) * Math.PI) + 0.01 * low;
    const d = 0.255 + 0.03 * Math.exp(-((y - 0.2) ** 2) * 9) * (z > 0 ? 1 : 0.6);
    const ellipse = (Math.pow(Math.pow(ax / w, 2.3) + Math.pow(Math.abs(z) / d, 2.3), 1 / 2.3) - 1) * 0.33;
    const shoulder = (y - 0.615 + 0.4 * Math.max(ax - 0.13, 0)) * 0.93;
    const torso = smoothMax(smoothMax(ellipse, shoulder, 0.17), HEM - 0.13 - y, 0.04);

    const px = ax - SLEEVE.x;
    const py = y - SLEEVE.y;
    const along = clamp(px * SLEEVE.dx + py * SLEEVE.dy, -0.05, 0.62);
    const sleeve =
      Math.hypot(px - along * SLEEVE.dx, py - along * SLEEVE.dy, z * 1.16) -
      (0.178 - along * 0.02 + 0.006 * Math.sin(along * 24 + z * 9));
    return smoothMin(torso, sleeve, 0.09) - hang - armpit;
  };

  /** The surface of `shirt()` as triangles: one vertex per grid cell it crosses ("surface nets"). */
  const buildMesh = () => {
    const step = 0.024;
    const from = [-1.12, -1.1, -0.4];
    const n = [94, 77, 34];
    const at = (i, j, k) => i + n[0] * (j + n[1] * k);
    const field = new Float32Array(n[0] * n[1] * n[2]);
    for (let k = 0; k < n[2]; k += 1) {
      for (let j = 0; j < n[1]; j += 1) {
        for (let i = 0; i < n[0]; i += 1) {
          field[at(i, j, k)] = shirt(from[0] + i * step, from[1] + j * step, from[2] + k * step);
        }
      }
    }

    const vertices = [];
    const triangles = [];
    const index = new Int32Array(field.length).fill(-1);
    const normal = (x, y, z) => {
      const e = 0.012;
      const g = [
        shirt(x + e, y, z) - shirt(x - e, y, z),
        shirt(x, y + e, z) - shirt(x, y - e, z),
        shirt(x, y, z + e) - shirt(x, y, z - e),
      ];
      const l = Math.hypot(...g) || 1;
      return g.map((v) => v / l);
    };

    for (let k = 0; k < n[2] - 1; k += 1) {
      for (let j = 0; j < n[1] - 1; j += 1) {
        for (let i = 0; i < n[0] - 1; i += 1) {
          const sum = [0, 0, 0];
          let crossings = 0;
          for (let a = 0; a < 8; a += 1) {
            for (let axis = 0; axis < 3; axis += 1) {
              if (!(a & (1 << axis))) {
                const b = a | (1 << axis);
                const p = [a & 1, (a >> 1) & 1, (a >> 2) & 1];
                const q = [b & 1, (b >> 1) & 1, (b >> 2) & 1];
                const fp = field[at(i + p[0], j + p[1], k + p[2])];
                const fq = field[at(i + q[0], j + q[1], k + q[2])];
                if (fp < 0 !== fq < 0) {
                  const t = fp / (fp - fq);
                  for (let c = 0; c < 3; c += 1) sum[c] += p[c] + t * (q[c] - p[c]);
                  crossings += 1;
                }
              }
            }
          }
          if (crossings) {
            const x = from[0] + (i + sum[0] / crossings) * step;
            const y = from[1] + (j + sum[1] / crossings) * step;
            const z = from[2] + (k + sum[2] / crossings) * step;
            const [nx, ny, nz] = normal(x, y, z);
            // How open the surroundings are: darker in the armpits and the folds.
            const r = 0.11;
            const open = clamp(shirt(x + nx * r, y + ny * r, z + nz * r) / r, 0, 1);
            index[at(i, j, k)] = vertices.length / 7;
            vertices.push(x, y, z, nx, ny, nz, open);
          }
        }
      }
    }

    const quad = (a, b, c, d, flip) => {
      if (flip) triangles.push(a, c, b, a, d, c);
      else triangles.push(a, b, c, a, c, d);
    };
    for (let k = 1; k < n[2] - 1; k += 1) {
      for (let j = 1; j < n[1] - 1; j += 1) {
        for (let i = 1; i < n[0] - 1; i += 1) {
          const inside = field[at(i, j, k)] < 0;
          const v = (di, dj, dk) => index[at(i - di, j - dj, k - dk)];
          if (inside !== field[at(i + 1, j, k)] < 0) quad(v(0, 1, 1), v(0, 0, 1), v(0, 0, 0), v(0, 1, 0), !inside);
          if (inside !== field[at(i, j + 1, k)] < 0) quad(v(1, 0, 1), v(1, 0, 0), v(0, 0, 0), v(0, 0, 1), !inside);
          if (inside !== field[at(i, j, k + 1)] < 0) quad(v(1, 1, 0), v(0, 1, 0), v(0, 0, 0), v(1, 0, 0), !inside);
        }
      }
    }
    return { vertices: new Float32Array(vertices), triangles: new Uint16Array(triangles) };
  };

  // --- The cloth ---------------------------------------------------------
  const VERTEX = `#version 300 es
    in vec3 position;
    in vec3 normal;
    in float open;
    uniform mat4 view;
    uniform mat3 turn;
    uniform mat4 projection;
    out vec3 p;
    out vec3 n;
    out vec3 eye;
    out float ao;
    void main() {
      p = position;
      n = normal;
      ao = open;
      vec4 v = view * vec4(turn * position, 1.0);
      eye = v.xyz;
      gl_Position = projection * v;
    }`;

  const FRAGMENT = `#version 300 es
    precision highp float;
    in vec3 p;
    in vec3 n;
    in vec3 eye;
    in float ao;
    uniform mat3 turn;
    uniform sampler2D front;
    uniform sampler2D back;
    out vec4 colour;

    float hash(vec3 q) {
      q = fract(q * vec3(0.1031, 0.1030, 0.0973));
      q += dot(q, q.yxz + 33.33);
      return fract((q.x + q.y) * q.z);
    }
    float noise(vec3 q) {
      vec3 i = floor(q), f = fract(q);
      f = f * f * (3.0 - 2.0 * f);
      return mix(
        mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
        mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y),
        f.z);
    }
    // Creases in the cloth that are finer than the mesh.
    float crease(vec3 q) {
      vec3 bent = q + 0.09 * vec3(noise(q * 3.0), noise(q * 3.0 + 9.0), 0.0);
      return 0.016 * noise(bent * vec3(7.0, 3.2, 7.0) + 40.0) + 0.006 * noise(bent * vec3(16.0, 9.0, 16.0));
    }
    // A band along an edge at distance d: its stitching, dark dashes.
    float stitch(float d, float at, float along) {
      return smoothstep(0.0035, 0.0012, abs(d - at)) * smoothstep(0.25, 0.45, abs(fract(along * 42.0) - 0.5) * 2.0);
    }

    void main() {
      float ax = abs(p.x);

      // The openings: the distance to each edge, positive on the shirt.
      float hem = p.y - (${HEM.toFixed(2)} + 0.035 * ax * ax);
      vec2 sleeve = vec2(${SLEEVE.dx.toFixed(2)}, ${SLEEVE.dy.toFixed(2)});
      float cuff = ${SLEEVE.length.toFixed(2)} - dot(vec2(ax, p.y) - vec2(${SLEEVE.x.toFixed(2)}, ${SLEEVE.y.toFixed(2)}), sleeve);
      // That line runs on through the body, where it must not cut.
      cuff = max(cuff, (0.62 - ax) * 4.0);
      vec2 r = vec2(0.195, mix(0.03, 0.2, smoothstep(-0.18, 0.19, p.z)));
      vec2 q = vec2(p.x, p.y - 0.62);
      float k = length(q / r);
      float neck = k * (k - 1.0) / max(length(q / (r * r)), 0.001);
      if (p.y > 0.62) neck = min(neck, ax - 0.195);

      float edge = min(hem, min(cuff, neck));
      float cover = clamp(edge / max(fwidth(edge), 1e-4) + 0.5, 0.0, 1.0);
      if (cover <= 0.0) discard;

      bool outside = gl_FrontFacing;
      vec3 N = normalize(n);
      vec3 e = vec3(0.006, 0.0, 0.0);
      float c0 = crease(p);
      vec3 slope = vec3(crease(p + e.xyy) - c0, crease(p + e.yxy) - c0, crease(p + e.yyx) - c0) / e.x;
      float collar = smoothstep(0.044, 0.038, neck);
      N = normalize(N - (slope - dot(slope, N) * N) * (1.0 - 0.8 * collar));

      // The collar is ribbed, and sewn on.
      float around = atan(q.x, -q.y);
      float rib = sin(around * 150.0) * collar;
      N = normalize(N + vec3(cos(around), sin(around), 0.0) * rib * 0.12);
      float seam = smoothstep(0.004, 0.0, abs(neck - 0.041));
      seam = max(seam, stitch(neck, 0.054, around * 0.2));
      seam = max(seam, stitch(hem, 0.045, p.x));
      seam = max(seam, stitch(hem, 0.055, p.x + 0.01));
      seam = max(seam, stitch(cuff, 0.045, p.z));
      seam = max(seam, stitch(cuff, 0.055, p.z + 0.01));
      // Where the sleeve is set in.
      float armhole = ax - 0.475 + 0.05 * smoothstep(0.45, 0.0, p.y) - 0.03 * cos(p.z * 6.0);
      if (p.y > -0.02) seam = max(seam, 0.8 * smoothstep(0.004, 0.0, abs(armhole)));

      vec3 base = vec3(${CLOTH});
      vec2 weave = p.xy * 420.0;
      float grain = 1.0 + (noise(vec3(weave, p.z * 420.0)) - 0.5) * 0.16 * clamp(1.5 - fwidth(weave.y), 0.0, 1.0);

      // The print, laid on straight from the front and from behind.
      vec4 ink = vec4(0.0);
      if (outside) {
        vec2 uv = vec2(p.z > 0.0 ? p.x : -p.x, 0.0) / 0.66 + 0.5;
        uv.y = ((p.z > 0.0 ? 0.33 : 0.43) - p.y) / 0.792;
        vec4 f = texture(front, uv);
        vec4 b = texture(back, uv);
        if (all(greaterThan(uv, vec2(0.0))) && all(lessThan(uv, vec2(1.0)))) ink = p.z > 0.0 ? f : b;
      }
      base = pow(base, vec3(2.2)) * grain;
      base = base * (1.0 - ink.a) + pow(ink.rgb / max(ink.a, 0.001), vec3(2.2)) * ink.a * mix(1.0, grain, 0.5);

      vec3 V = normalize(-eye);
      vec3 L = normalize(turn * N);
      if (!outside) L = -L;
      float key = max(dot(L, normalize(vec3(-0.55, 0.65, 0.75))) * 0.85 + 0.15, 0.0);
      float fill = max(dot(L, normalize(vec3(0.9, 0.1, 0.45))), 0.0);
      float sky = 0.5 + 0.5 * L.y;
      float rim = pow(1.0 - max(dot(L, V), 0.0), 3.0);
      float shade = mix(0.45, 1.0, ao);
      vec3 lit = base * (key * vec3(1.12, 1.08, 1.02) + fill * vec3(0.2, 0.23, 0.28) + (0.16 + 0.2 * sky)) * shade;
      // Cotton catches light at its edges: this is what draws a black shirt.
      lit += rim * vec3(0.085, 0.09, 0.1) * shade;
      lit += pow(max(dot(reflect(-normalize(vec3(-0.55, 0.65, 0.75)), L), V), 0.0), 9.0) * 0.022 * (1.0 + ink.a);
      lit *= 1.0 - 0.4 * seam;

      if (!outside) {
        // Inside, it gets darker further from the opening.
        lit *= 0.62 * mix(0.25, 1.0, smoothstep(0.4, 0.0, edge));
        if (p.z < 0.0 && ax < 0.05 && abs(p.y - 0.478) < 0.028) lit = vec3(0.5) * (0.6 + 0.4 * key);
      }

      colour = vec4(pow(lit, vec3(1.0 / 2.2)), 1.0) * cover;
    }`;

  const compile = (type, source) => {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    return shader;
  };
  const program = gl.createProgram();
  gl.attachShader(program, compile(gl.VERTEX_SHADER, VERTEX));
  gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT));
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    if (!gl.isContextLost()) console.warn('T-shirt viewer:', gl.getProgramInfoLog(program));
    return;
  }
  gl.useProgram(program);
  const uniform = (name) => gl.getUniformLocation(program, name);

  const mesh = buildMesh();
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, mesh.vertices, gl.STATIC_DRAW);
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, mesh.triangles, gl.STATIC_DRAW);
  [
    ['position', 3, 0],
    ['normal', 3, 12],
    ['open', 1, 24],
  ].forEach(([name, size, offset]) => {
    const location = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(location);
    gl.vertexAttribPointer(location, size, gl.FLOAT, false, 28, offset);
  });
  gl.enable(gl.DEPTH_TEST);
  gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE);

  // --- The prints --------------------------------------------------------
  /** A print as a texture. Without a URL that side stays plain. */
  const loadPrint = (url) => {
    const image = new Image();
    return new Promise((resolve, reject) => {
      image.onload = () => {
        // Drawn on a sheet the shape of the printed area (5:6) first, as large as fits, from the top.
        const sheet = document.createElement('canvas');
        sheet.width = 1200;
        sheet.height = 1440;
        if (url) {
          const shape = image.naturalWidth / image.naturalHeight || 5 / 6;
          const width = Math.min(sheet.width, sheet.height * shape);
          sheet.getContext('2d').drawImage(image, (sheet.width - width) / 2, 0, width, width / shape);
        }
        const texture = gl.createTexture();
        gl.bindTexture(gl.TEXTURE_2D, texture);
        gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, sheet);
        gl.generateMipmap(gl.TEXTURE_2D);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        const sharp = gl.getExtension('EXT_texture_filter_anisotropic');
        if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);
        resolve(texture);
      };
      image.onerror = reject;
      if (url) image.src = url;
      else image.onload();
    });
  };

  // --- Turning it --------------------------------------------------------
  const TAU = Math.PI * 2;
  const turner = root.querySelector('[data-tshirt-turn]');
  const sides = [...root.querySelectorAll('[data-tshirt-side]')];
  const calm = window.matchMedia('(prefers-reduced-motion: reduce)');
  const REST = -0.38; // A little to one side shows that it is not a flat picture.
  const LEVEL = 0.04;
  const look = { yaw: REST, pitch: LEVEL,spin: 0, target: null };
  let prints = null;
  let frame = 0;
  let last = 0;

  const describe = () => {
    const front = Math.cos(look.yaw) >= 0;
    sides.forEach((button) => {
      button.setAttribute('aria-pressed', String((button.getAttribute('data-tshirt-side') === 'front') === front));
    });
    const degrees = Math.round((((look.yaw % TAU) + TAU) % TAU) * (360 / TAU)) % 360;
    turner.value = degrees > 180 ? degrees - 360 : degrees;
    turner.setAttribute('aria-valuetext', `${turner.value}°, ${front ? 'front' : 'back'}`);
    const label = `The T-shirt, seen from the${front ? 'front' : 'back'}`;
    if (canvas.getAttribute('aria-label') !== label) canvas.setAttribute('aria-label', label);
  };

  const draw = () => {
    const ratio = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.round(canvas.clientWidth * ratio);
    const h = Math.round(canvas.clientHeight * ratio);
    if (!w || !h || !prints) return;
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
    }
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

    // The whole shirt fits at any shape of canvas: half of it is 0.79 wide and 0.77 high, and nearer when it turns.
    const aspect = w / h;
    const lens = 3.6;
    const away = Math.max(lens * 0.96, (lens * 0.94) / aspect) + 0.3;
    const near = 0.5;
    const far = 12;
    gl.uniformMatrix4fv(uniform('projection'), false, [
      lens / aspect, 0, 0, 0,
      0, lens, 0, 0,
      0, 0, (far + near) / (near - far), -1,
      0, 0, (2 * far * near) / (near - far), 0,
    ]);
    gl.uniformMatrix4fv(uniform('view'), false, [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0.15, -away, 1]);
    const [sy, cy, sp, cp] = [Math.sin(look.yaw), Math.cos(look.yaw), Math.sin(look.pitch), Math.cos(look.pitch)];
    gl.uniformMatrix3fv(uniform('turn'), false, [cy, sp * sy, -cp * sy, 0, cp, sp, sy, -sp * cy, cp * cy]);
    prints.forEach((texture, unit) => {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.uniform1i(uniform(unit ? 'back' : 'front'), unit);
    });
    gl.drawElements(gl.TRIANGLES, mesh.triangles.length, gl.UNSIGNED_SHORT, 0);
  };

  /** Draws, and keeps going only while something moves. */
  const tick = (now) => {
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    frame = 0;
    let moving = false;
    if (look.target !== null) {
      const left = look.target - look.yaw;
      if (calm.matches || Math.abs(left) < 0.002) {
        look.yaw = look.target;
        look.pitch = LEVEL;
        look.target = null;
      } else {
        const ease = 1 - Math.exp(-dt * 5.5);
        look.yaw += left * ease;
        look.pitch += (LEVEL - look.pitch) * ease;
        moving = true;
      }
    } else if (Math.abs(look.spin) > 0.02) {
      look.yaw += look.spin * dt;
      look.spin *= Math.exp(-dt * 3.2);
      moving = true;
    }
    describe();
    draw();
    if (moving) update();
  };
  const update = () => {
    if (frame) return;
    if (performance.now() - last > 100) last = performance.now();
    frame = requestAnimationFrame(tick);
  };
  /** Turns to an angle the short way round. */
  const turnTo = (angle) => {
    look.spin = 0;
    look.target = look.yaw + ((((angle - look.yaw + Math.PI) % TAU) + TAU) % TAU) - Math.PI;
    update();
  };

  let grip = null;
  canvas.addEventListener('pointerdown', (event) => {
    if (event.button) return;
    canvas.setPointerCapture(event.pointerId);
    grip = { id: event.pointerId, x: event.clientX, y: event.clientY, at: event.timeStamp };
    look.spin = 0;
    look.target = null;
    root.classList.add('is-turning', 'was-turned');
  });
  canvas.addEventListener('pointermove', (event) => {
    if (!grip || event.pointerId !== grip.id) return;
    const scale = 3.6 / canvas.clientWidth;
    const dx = (event.clientX - grip.x) * scale;
    const dt = Math.max(event.timeStamp - grip.at, 1) / 1000;
    look.yaw += dx;
    look.spin = clamp(look.spin * 0.6 + (dx / dt) * 0.4, -7, 7);
    // A finger moving up or down scrolls the page, so only a mouse or a pen tilts.
    if (event.pointerType !== 'touch') {
      look.pitch = clamp(look.pitch + (event.clientY - grip.y) * scale * 0.5, -0.3, 0.45);
    }
    Object.assign(grip, { x: event.clientX, y: event.clientY, at: event.timeStamp });
    update();
  });
  const release = (event) => {
    if (!grip || event.pointerId !== grip.id) return;
    // Held still before letting go: it stays there.
    if (calm.matches || event.timeStamp - grip.at > 80) look.spin = 0;
    grip = null;
    root.classList.remove('is-turning');
    update();
  };
  canvas.addEventListener('pointerup', release);
  canvas.addEventListener('pointercancel', release);

  turner.addEventListener('input', () => {
    look.spin = 0;
    look.target = null;
    look.yaw = (turner.valueAsNumber * TAU) / 360;
    update();
  });
  sides.forEach((button) => {
    button.addEventListener('click', () => {
      turnTo(button.getAttribute('data-tshirt-side') === 'front' ? 0 : Math.PI);
    });
  });

  const showFlat = () => root.classList.remove('is-ready');
  canvas.addEventListener('webglcontextlost', showFlat);

  Promise.all([loadPrint(root.getAttribute('data-front')), loadPrint(root.getAttribute('data-back'))])
    .then((textures) => {
      prints = textures;
      root.classList.add('is-ready');
      new ResizeObserver(update).observe(canvas);
      if (!calm.matches) {
        // It turns to face the visitor once, the first time it is on screen.
        look.yaw = REST - 2.2;
        const arrival = new IntersectionObserver(
          (entries) => {
            if (!entries.some((entry) => entry.isIntersecting)) return;
            arrival.disconnect();
            if (!grip) turnTo(REST);
          },
          { threshold: 0.35 },
        );
        arrival.observe(canvas);
      }
      update();
    })
    .catch(showFlat);
})();
