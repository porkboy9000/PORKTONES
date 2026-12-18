"""Build the 114-second training and evaluation WAV using six dry guitar takes."""
import argparse
from hashlib import sha256
from pathlib import Path
import wave
import numpy as np

def read_take(path):
    with wave.open(str(path), 'rb') as stream:
        if stream.getparams()[:3] != (1, 3, 48000):
            raise ValueError(f'{path} must be mono 24-bit PCM at 48 kHz')
        audio = stream.readframes(stream.getnframes())
    values = np.frombuffer(audio, dtype=np.uint8).reshape(-1, 3)
    signal = (values[:, 2].view('i1').astype('f') * 65536 +
              values[:, 1].astype('f') * 256 + values[:, 0]) / 8388608
    chunks = signal[:len(signal)//48000*48000].reshape(-1, 48000)
    return chunks[chunks.std(axis=1) > .003]

def prepare(paths, folder):
    if len(paths) != 6 or len(set(p.resolve() for p in paths)) != 6:
        raise ValueError('Supply six different DI recordings')
    dest, digest = folder/'stim.wav', folder/'stim.sha256'
    if dest.exists() or digest.exists():
        raise FileExistsError('Back up and move both existing stimulus files first')
    training, test = [], []
    for path, length in zip(paths, [16, 16, 16, 9, 16, 16]):
        takes = read_take(path)
        if len(takes) < length + 2:
            raise ValueError(f'{path} needs {length+2} active seconds')
        training.append(takes[:length].ravel())
        test.append(takes[-2:].ravel())
    dry = np.concatenate(training)
    silence = np.zeros(48000)
    signal = np.concatenate([silence, dry, dry[:480000]*.18, silence, *test, silence])
    pcm = (signal.clip(-.99999, .99999)*8388608).astype('<i4')
    with wave.open(str(dest), 'wb') as stream:
        stream.setparams((1, 3, 48000, 0, 'NONE', 'NONE'))
        stream.writeframes(pcm.view('u1').reshape(-1, 4)[:, :3].tobytes())
    digest.write_text(sha256(dest.read_bytes()).hexdigest() + '\n')

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('takes', nargs=6, type=Path)
    prepare(parser.parse_args().takes, Path(__file__).resolve().parent)
