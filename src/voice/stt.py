import subprocess
import os
from typing import Optional

STT_AVAILABLE = False

class WhisperSTT:
    """Speech-to-Text using whisper.cpp."""

    def __init__(self, model_path: str = 'models/ggml-tiny.en.bin'):
        """Initialize with path to whisper.cpp model."""
        self.model_path = model_path
        self.whisper_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../whisper.cpp'))
        if not os.path.exists(self.whisper_dir):
            print(f'WARNING: whisper.cpp directory not found at {self.whisper_dir}. STT may fail.')

    def transcribe(self, audio_file: str) -> Optional[str]:
        """Transcribe audio file to text using whisper.cpp."""
        try:
            wav_file = 'temp_stt_input.wav'
            subprocess.run([
                'ffmpeg', '-i', audio_file, '-ar', '16000', '-ac', '1', '-c:a', 'pcm_s16le', wav_file
            ], check=True, capture_output=True)

            whisper_executable = os.path.join(self.whisper_dir, 'main')
            if not os.path.exists(whisper_executable):
                raise FileNotFoundError(f'Whisper executable not found at {whisper_executable}.')

            result = subprocess.run([
                whisper_executable,
                '-m', os.path.join(self.whisper_dir, self.model_path),
                '-f', wav_file,
                '--language', 'en'
            ], capture_output=True, text=True, check=True)

            os.remove(wav_file)
            return result.stdout.strip()

        except FileNotFoundError as fnf_error:
            print(f'STT File Error: {fnf_error}')
            return None
        except subprocess.CalledProcessError as cpe:
            print(f'STT subprocess error: {cpe}\nStderr: {cpe.stderr}')
            return None
        except Exception as e:
            print(f'STT Error: {e}')
            return None