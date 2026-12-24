"""Encoder spike: can automated Chrome render WebGL and encode H.264 on this GPU?

    python -m pip install playwright
    python scripts/encoder_spike.py

Needs installed Google Chrome. ffmpeg/ffprobe and nvidia-smi are used if present.
Results are written to dist/spike/.
"""
import argparse
import json
import platform
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PAGE = r"""<!doctype html><meta charset="utf-8"><title>spike</title><script type="module">
const VS = `#version 300 es
in vec3 p; in vec3 c; uniform float a; out vec3 v;
void main(){
  float s=sin(a), k=cos(a);
  vec3 q=vec3(k*p.x+s*p.z, p.y, -s*p.x+k*p.z);
  q=vec3(q.x, .866*q.y-.5*q.z, .5*q.y+.866*q.z);
  gl_Position=vec4(q.x*1.5, q.y*.84375, -q.z*.5, 1.);
  v=c;
}`;
const FS = `#version 300 es
precision mediump float; in vec3 v; out vec4 o; void main(){o=vec4(v,1.);}`;

function cube(gl) {
  const prog = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, VS], [gl.FRAGMENT_SHADER, FS]]) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(prog, s);
  }
  gl.linkProgram(prog); gl.useProgram(prog);
  const data = [];
  for (let axis = 0; axis < 3; axis++) for (const side of [-.4, .4]) {
    const color = [.25, .45, .65];
    color[axis] = side > 0 ? 1 : .7;
    for (const [u, w] of [[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]]) {
      const p = [0, 0, 0];
      p[axis] = side; p[(axis+1)%3] = u*.4; p[(axis+2)%3] = w*.4;
      data.push(...p, ...color);
    }
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
  for (const [name, offset] of [['p', 0], ['c', 12]]) {
    const loc = gl.getAttribLocation(prog, name);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 3, gl.FLOAT, false, 24, offset);
  }
  gl.enable(gl.DEPTH_TEST);
  return gl.getUniformLocation(prog, 'a');
}

const config = (w, h, fps, hw) => ({
  codec: h > 1280 ? 'avc1.42E028' : 'avc1.42E01F', width: w, height: h, framerate: fps,
  bitrate: h > 1280 ? 10_000_000 : 5_000_000, hardwareAcceleration: hw,
  latencyMode: 'quality', avc: {format: 'annexb'},
});

window.probe = async (fps) => {
  const gl = document.createElement('canvas').getContext('webgl2', {powerPreference: 'high-performance'});
  if (!gl) throw new Error('WebGL2 unavailable');
  const info = gl.getExtension('WEBGL_debug_renderer_info');
  const support = {};
  if (typeof VideoEncoder === 'undefined') throw new Error('WebCodecs unavailable');
  for (const [w, h] of [[720, 1280], [1080, 1920]])
    for (const hw of ['prefer-hardware', 'prefer-software'])
      support[`${w}x${h} ${hw}`] = (await VideoEncoder.isConfigSupported(config(w, h, fps, hw))).supported;
  return {renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
          browser: navigator.userAgent, support};
};

window.encodeRun = async ({width, height, fps, frames, hw}) => {
  const source = new OffscreenCanvas(width, height);
  const gl = source.getContext('webgl2', {antialias: true, powerPreference: 'high-performance'});
  const angle = cube(gl);
  const out = new OffscreenCanvas(width, height);
  const ctx = out.getContext('2d', {alpha: false});
  const chunks = [];
  let error = null;
  const encoder = new VideoEncoder({
    output: (chunk) => { const b = new Uint8Array(chunk.byteLength); chunk.copyTo(b); chunks.push(b); },
    error: (e) => { error = e; },
  });
  encoder.configure(config(width, height, fps, hw));
  const start = performance.now();
  for (let i = 0; i < frames && !error; i++) {
    gl.viewport(0, 0, width, height);
    gl.clearColor(.09, .14, .23, 1);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.uniform1f(angle, i * 2 * Math.PI / (fps * 4));
    gl.drawArrays(gl.TRIANGLES, 0, 36);
    ctx.drawImage(source, 0, 0);
    ctx.font = `bold ${width / 14}px sans-serif`;
    ctx.textAlign = 'center';
    ctx.fillStyle = 'white';
    ctx.fillText(`frame ${i}`, width / 2, height * .8);
    const frame = new VideoFrame(out, {timestamp: Math.round(i * 1e6 / fps)});
    encoder.encode(frame, {keyFrame: i % (fps * 2) === 0});
    frame.close();
    while (encoder.encodeQueueSize > 8 && !error)
      await new Promise((r) => { encoder.addEventListener('dequeue', r, {once: true}); setTimeout(r, 50); });
  }
  if (error) throw error;
  await encoder.flush();
  const seconds = (performance.now() - start) / 1000;
  encoder.close();
  await fetch('/video', {method: 'POST', body: new Blob(chunks)});
  return {seconds, chunks: chunks.length};
};
window.ready = true;
</script>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGE.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.server.video.write_bytes(self.rfile.read(int(self.headers['Content-Length'])))
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


def nvidia_sample():
    """Return (encoder %, VRAM MiB) for the first NVIDIA GPU, or None."""
    try:
        text = subprocess.check_output(
            ['nvidia-smi', '--query-gpu=utilization.encoder,memory.used',
             '--format=csv,noheader,nounits'], text=True, timeout=5, stderr=subprocess.DEVNULL)
        encoder, memory = text.splitlines()[0].split(',')
        return int(encoder), int(memory)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


class GpuMonitor:
    def __init__(self):
        self.baseline = nvidia_sample()
        self.samples = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._poll, daemon=True)

    def _poll(self):
        while not self.stop.is_set():
            sample = nvidia_sample()
            if sample:
                self.samples.append(sample)
            self.stop.wait(0.1)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join()

    def report(self):
        if not self.baseline or not self.samples:
            return None
        return {'peak_encoder_percent': max(s[0] for s in self.samples),
                'baseline_vram_mib': self.baseline[1],
                'peak_vram_mib': max(s[1] for s in self.samples)}


def mux(video, fps):
    """Mux the raw stream and count decoded frames; None if FFmpeg is missing."""
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        return None
    mp4 = video.with_suffix('.mp4')
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-f', 'h264',
                    '-i', str(video), '-c:v', 'copy', '-bsf:v', f'setts=ts=N/({fps}*TB):duration=1/({fps}*TB)', '-movflags', '+faststart', str(mp4)], check=True)
    count = subprocess.check_output(
        ['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
         'stream=nb_read_frames', '-of', 'csv=p=0', str(mp4)], text=True)
    return {'file': str(mp4), 'decoded_frames': int(count.strip())}


def main():
    from playwright.sync_api import sync_playwright
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--frames', type=int, default=300)
    parser.add_argument('--fps', type=int, default=30)
    parser.add_argument('--size', choices=['720x1280', '1080x1920'], default='720x1280')
    parser.add_argument('--headed', action='store_true', help='show the Chrome window')
    parser.add_argument('--browser', default='chrome', help='Playwright channel')
    args = parser.parse_args()
    if args.frames < 1 or args.fps < 1:
        parser.error('frames and fps must be positive')
    width, height = map(int, args.size.split('x'))
    out = ROOT / 'dist' / 'spike'
    out.mkdir(parents=True, exist_ok=True)

    flags = ['--enable-gpu', '--force_high_performance_gpu']
    if platform.system() == 'Windows':
        flags.append('--use-angle=d3d11')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.video = out / 'spike.h264'
    server.video.unlink(missing_ok=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    report = {'os': platform.platform(), 'headed': args.headed, 'flags': flags,
              'size': args.size, 'fps': args.fps, 'frames': args.frames}
    problems = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=args.browser, headless=not args.headed, args=flags)
            page = browser.new_page()
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            page.wait_for_function('window.ready === true', timeout=30000)
            report.update(page.evaluate('(fps) => window.probe(fps)', args.fps))
            support = report['support']
            if any(n in report['renderer'].lower() for n in ('swiftshader', 'llvmpipe', 'basic render')):
                problems.append('WebGL is running in software')
            elif 'nvidia' not in report['renderer'].lower():
                problems.append('WebGL is not using the NVIDIA GPU')
            hardware = support[f'{args.size} prefer-hardware']
            if not hardware:
                problems.append('Hardware H.264 encoding is not supported')
            if hardware or support[f'{args.size} prefer-software']:
                mode = 'prefer-hardware' if hardware else 'prefer-software'
                with GpuMonitor() as monitor:
                    result = page.evaluate('(o) => window.encodeRun(o)', {
                        'width': width, 'height': height, 'fps': args.fps,
                        'frames': args.frames, 'hw': mode})
                report['encode'] = dict(result, mode=mode,
                                        frames_per_second=round(args.frames / result['seconds'], 1))
                report['nvidia'] = monitor.report()
                if result['chunks'] != args.frames:
                    problems.append('Chunk count does not match frame count')
                report['mux'] = mux(server.video, args.fps)
                if report['mux'] and report['mux']['decoded_frames'] != args.frames:
                    problems.append('Decoded frame count does not match')
                if hardware and not (report['nvidia'] or {}).get('peak_encoder_percent'):
                    problems.append('NVENC activity not seen (check Task Manager, or retry with --frames 1800)')
            else:
                problems.append('No H.264 encoder available in WebCodecs')
            browser.close()
    except Exception as exc:  # record the failure so the report is still useful
        problems.append(f'{type(exc).__name__}: {exc}')
    finally:
        server.shutdown()
        server.server_close()

    report['problems'] = problems
    report['verdict'] = 'Use WebCodecs' if not problems else 'Review problems before choosing'
    text = json.dumps(report, indent=2)
    (out / 'report.json').write_text(text, encoding='utf-8')
    print(text)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
