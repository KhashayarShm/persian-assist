from pydub import AudioSegment
from pathlib import Path

def convert_to_wav(input_path):
    input_path = Path(input_path)
    output_path = input_path.with_suffix('.wav')
    audio = AudioSegment.from_file(input_path)
    audio = (     
        audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)
    )
    audio.export(output_path, format='wav')
    return output_path