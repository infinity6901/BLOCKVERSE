"""Deterministic headless render: WebGL + WebCodecs in Chrome, muxed (not re-encoded) by FFmpeg."""
import argparse, json, os, pathlib, platform, subprocess, tempfile, threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
PAGE = b'<!doctype html><meta charset="utf-8"><script type="module" src="/preview/engine.mjs"></script>'

class RenderHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.mjs': 'text/javascript', '.js': 'text/javascript'}

    def reply(self, data, kind):
        self.send_response(200)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/':
            self.reply(PAGE, 'text/html; charset=utf-8')
        elif path == '/job.json':
            self.reply(json.dumps(self.server.job).encode('utf-8'), 'application/json')
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != '/video':
            self.send_error(404)
            return
        self.server.video.write_bytes(self.rfile.read(int(self.headers['Content-Length'])))
        self.reply(b'ok', 'text/plain')

    def log_message(self, *args):
        pass

def validate_scene(scene):
    def keys(value, name, camera=False):
        if not isinstance(value, list) or not value:
            raise ValueError(f'{name}: non-empty keys required')
        previous = -1
        for key in value:
            if not isinstance(key, dict):
                raise ValueError(f'{name}: key must be an object')
            t = key.get('time')
            if type(t) not in (int, float) or not previous < t <= 60:
                raise ValueError(f'{name}: key times must strictly increase within 0..60')
            previous = t
            for field in (('position', 'target') if camera else ('position',)):
                v = key.get(field)
                if not isinstance(v, list) or len(v) != 3 or any(type(x) not in (int, float) or not -1000 < x < 1000 for x in v):
                    raise ValueError(f'{name}: invalid {field}')
    if not isinstance(scene, dict) or not isinstance(scene.get('actors'), list) or not scene['actors']:
        raise ValueError('actors required')
    for i, actor in enumerate(scene['actors']):
        keys(actor.get('keys'), f'actor {i}')
        previous = 0
        for cue in actor.get('actions', []):
            start, end = cue.get('start'), cue.get('end')
            if type(start) not in (int,float) or type(end) not in (int,float) or not 0 <= start < end <= 60 or start < previous:
                raise ValueError(f'actor {i}: invalid action timing')
            if cue.get('type') not in ('walk','run','wave','idle') or cue.get('expression','neutral') not in ('neutral','happy','angry','shocked','sad'):
                raise ValueError(f'actor {i}: unsupported performance cue')
            previous = end
    keys(scene.get('camera', {}).get('keys'), 'camera', True)
    if not isinstance(scene.get('platforms'), list):
        raise ValueError('platforms must be a list')
    return scene

def render(scene, output, *, duration, fps=30, width=720, height=1280, cues=(), audio=None,
           browser_channel=None, allow_software=None):
    """Encode each frame once in the browser, then mux (with audio if given)."""
    from playwright.sync_api import sync_playwright
    browser_channel = browser_channel or os.environ.get('BLOCKVERSE_BROWSER', 'chrome')
    if allow_software is None:
        allow_software = os.environ.get('BLOCKVERSE_ALLOW_SOFTWARE') == '1'
    frames = round(duration * fps)
    out = pathlib.Path(output).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    flags = ['--enable-gpu', '--force_high_performance_gpu']
    if allow_software:
        flags = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox']
    elif platform.system() == 'Windows':
        flags.append('--use-angle=d3d11')
    # The temporary directory sits beside the output so the final rename is atomic.
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tmp = pathlib.Path(tmp)
        server = ThreadingHTTPServer(('127.0.0.1', 0), partial(RenderHandler, directory=str(ROOT)))
        server.job = {'scene': scene, 'cues': list(cues), 'width': width, 'height': height,
                      'fps': fps, 'frames': frames, 'allowSoftware': allow_software}
        server.video = tmp / 'video.h264'
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        errors = []
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel=browser_channel, args=flags)
                page = browser.new_page()
                page.on('pageerror', lambda err: errors.append(str(err)))
                # three.js reports shader compile failures only on the console.
                page.on('console', lambda msg: errors.append(msg.text[:400])
                        if msg.type == 'error' and 'THREE.' in msg.text else None)
                page.on('response', lambda res: errors.append(f'HTTP {res.status}: {res.url}')
                        if res.status >= 400 and not res.url.endswith('/favicon.ico') else None)
                page.goto(f'http://127.0.0.1:{server.server_port}/', wait_until='load')
                try:
                    page.wait_for_function('window.ready === true || Boolean(window.renderError)', timeout=30000)
                except Exception as exc:
                    raise RuntimeError(f'Render initialization timeout; {errors}') from exc
                error = page.evaluate('window.renderError || null')
                if error:
                    raise RuntimeError(f'Render initialization failed: {error}')
                used = page.evaluate('() => window.encodeVideo()')
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()
        if errors:
            raise RuntimeError(f'Render page errors: {errors}')
        staged = tmp / 'finished.mp4'
        command = ['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(fps), '-f', 'h264', '-i', str(server.video)]
        if audio:
            command += ['-i', str(pathlib.Path(audio).resolve()), '-map', '0:v:0', '-map', '1:a:0',
                        '-c:a', 'aac', '-af', 'apad', '-t', str(duration)]
        # Raw H.264 carries no timestamps, so assign them from the frame index.
        command += ['-c:v', 'copy', '-bsf:v', f'setts=ts=N/({fps}*TB):duration=1/({fps}*TB)', '-movflags', '+faststart', str(staged)]
        subprocess.run(command, check=True)
        meta = json.loads(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0', '-show_entries',
             'stream=width,height,nb_read_frames,duration', '-of', 'json', str(staged)]))['streams'][0]
        if ((meta['width'], meta['height'], int(meta['nb_read_frames'])) != (width, height, frames)
                or abs(float(meta['duration']) - frames / fps) > .05):
            raise RuntimeError(f'Unexpected video stream: {meta}')
        os.replace(staged, out)
    return dict(meta, **used)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--scene', default='examples/cinematic_escape.json')
    p.add_argument('--output', default='dist/blockverse-test-001.mp4')
    p.add_argument('--fps', type=int, default=30)
    p.add_argument('--duration', type=int, default=12)
    p.add_argument('--browser', help='Playwright channel (default: chrome)')
    p.add_argument('--allow-software', action='store_true', default=None, help='permit CPU rendering and encoding')
    a = p.parse_args()
    if not 1 <= a.fps <= 60 or not 1 <= a.duration <= 60:
        p.error('fps and duration must be 1..60')
    scene = validate_scene(json.loads((ROOT / a.scene).read_text(encoding='utf-8')))
    print(json.dumps(render(scene, ROOT / a.output, duration=a.duration, fps=a.fps,
                            browser_channel=a.browser, allow_software=a.allow_software), indent=2))

if __name__ == '__main__':
    main()
