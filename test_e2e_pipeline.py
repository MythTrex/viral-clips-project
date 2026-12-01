import sys
import os

sys.path.insert(0, r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System')
from app.audio_analyzer import AudioAnalyzer
from app.transcriber import SpeechTranscriber
from app.visual_analyzer import VisualAnalyzer
from app.subtitle_gen import SubtitleGenerator
from app.video_editor import VideoEditor
from app.quality_control import QualityControl

slice_path = r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\test_slice.mp4'
ffmpeg = r'C:\Users\Harsh\AppData\Local\Programs\ffmpeg\ffmpeg.exe'
ffprobe = r'C:\Users\Harsh\AppData\Local\Programs\ffmpeg\ffprobe.exe'

aa = AudioAnalyzer(ffmpeg_path=ffmpeg)
audio = aa.extract_pcm_audio(slice_path)
print(f"Audio extracted: {len(audio)} samples")

st = SpeechTranscriber(model_size='tiny', device='cpu', compute_type='int8')
transcript = st.transcribe_audio(audio)
print("Transcript:", transcript['text'])
print("Words count:", len(transcript['words']))

sg = SubtitleGenerator(pos_y=620)
ass_path = r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\test_sub.ass'
sg.generate_ass(transcript['words'], ass_path, clip_start_offset=0.0, watermark=None)

va = VisualAnalyzer(sample_fps=2.0)
v_metrics = va.analyze_video_segment(slice_path)
print("Facecam crop:", v_metrics['facecam_crop'])

ve = VideoEditor(ffmpeg_path=ffmpeg, ffprobe_path=ffprobe)
test_out = r'C:\Users\Harsh\.gemini\antigravity\scratch\AI_Clipping_System\test_render_out.mp4'
ok = ve.render_clip(
    slice_path,
    start_sec=0.0,
    duration_sec=8.0,
    output_path=test_out,
    facecam_crop=v_metrics['facecam_crop'],
    ass_subtitle_path=ass_path,
    watermark=None
)
print("Render success:", ok)

qc = QualityControl(ffprobe_path=ffprobe)
passed, report = qc.verify_clip(test_out)
print("QC passed:", passed)
print("QC details:", report)
