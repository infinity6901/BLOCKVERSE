import argparse
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .scene import SceneError, load

ROOT = Path(__file__).resolve().parent.parent


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'generate':
        from .pipeline import main as generate
        sys.argv.pop(1)
        return generate()
    if len(sys.argv) > 1 and sys.argv[1] == 'doctor':
        from .doctor import main as doctor
        return doctor(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == 'benchmark':
        from .benchmark import main as benchmark
        return benchmark(sys.argv[2:])
    parser = argparse.ArgumentParser(prog='blockverse')
    commands = parser.add_subparsers(dest='command', required=True)
    check = commands.add_parser('validate')
    check.add_argument('scene')
    serve = commands.add_parser('serve')
    serve.add_argument('--port', type=int, default=8000)
    args = parser.parse_args()
    if args.command == 'validate':
        try:
            scene = load(args.scene)
        except SceneError as exc:
            parser.exit(1, f'Invalid scene: {exc}\n')
        print(f"Valid: {scene['title']}")
    else:
        if not 1 <= args.port <= 65535:
            parser.error('invalid port')
        handler = partial(SimpleHTTPRequestHandler, directory=str(ROOT))
        with ThreadingHTTPServer(('127.0.0.1', args.port), handler) as server:
            print(f'http://127.0.0.1:{args.port}/preview/', flush=True)
            server.serve_forever()


if __name__ == '__main__':
    main()
