"""Exercise bundled vision inference in a VM, without treating a fixture as a location test."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def verify(folder, destination, run):
    directory = destination / 'scene-check'
    directory.mkdir()
    suffix = '.exe' if sys.platform == 'win32' else ''
    helper = folder / 'speech-tools/llama' / ('llama-mtmd-cli' + suffix)
    env = dict(os.environ, LD_LIBRARY_PATH=str(helper.parent))
    help_result = subprocess.run([str(helper), '--help'], capture_output=True, env=env, timeout=60)
    assert help_result.returncode == 0, help_result.stderr
    assert b'--json-schema' in help_result.stdout + help_result.stderr
    # A uniform image has no distinctive geographic evidence. This tests actual
    # model loading, image encoding, structured generation and abstention only.
    image = directory / 'uniform.ppm'
    image.write_bytes(b'P6\n320 240\n255\n' + bytes([100, 140, 180]) * 320 * 240)
    video = directory / 'recording-录影.mkv'
    ffmpeg = folder / ('ffmpeg' + suffix) if sys.platform == 'win32' else Path('ffmpeg')
    subprocess.run([str(ffmpeg), '-v', 'error', '-loop', '1', '-i', str(image),
                    '-t', '2', '-r', '1', '-c:v', 'ffv1', '-threads', '2', str(video)], check=True, timeout=60)
    cache = directory / 'Model cache with spaces'
    arguments = ['scene-clues', '--input', video, '--frames', '1', '--cache', cache]
    missing = directory / 'missing.json'
    run('scene-missing-offline-model', ['--offline', *arguments, '--output', missing], 1)
    assert not missing.exists()
    assert 'offline' in (destination / 'scene-missing-offline-model.log').read_text(encoding='utf-8').lower()
    output = directory / 'uniform.json'
    run('scene-real-model', [*arguments, '--output', output], timeout=2400)
    report = json.loads(output.read_text(encoding='utf-8'))
    assert report['status'] == 'insufficient_visual_evidence' and not report['interpretation']['hypotheses']
    assert len(report['frames']) == 1 and len(report['models']) == 2
    assert report['media_sha256'] == hashlib.sha256(video.read_bytes()).hexdigest()
    offline = directory / 'offline.json'
    run('scene-cached-offline', ['--offline', *arguments, '--output', offline], timeout=1200)
    cached = json.loads(offline.read_text(encoding='utf-8'))
    assert cached['network_disabled'] and cached['status'] == 'insufficient_visual_evidence'
    assert cached['frames'] == report['frames'] and cached['models'] == report['models']
    preserved = output.read_bytes()
    run('scene-preserve-report', [*arguments, '--output', output], 1)
    assert output.read_bytes() == preserved
    record = {'scope': 'Real bundled vision runtime on a generated uniform frame; model downloads, offline reuse, Unicode paths, abstention and output preservation. No location accuracy claim.',
              'model_ids': [m['id'] for m in report['models']], 'passed': True}
    (directory / 'qualification.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    return output
