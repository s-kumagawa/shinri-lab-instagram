"""VOICEVOX でセリフを読み上げる（ストーリー型リールの声）。
声の割り当て：ミナ＝春日部つむぎ、ハカセ＝ちび式じい、タクミ＝玄野武宏。
使った声は CREDITS に記録され、build.py がキャプションに「VOICEVOX:〇〇」を入れる（利用規約で必須）。
入っていなければ tools/setup_voicevox.sh を自動で実行する。"""
import os, re, subprocess, io, wave
import numpy as np

D = '/opt/voicevox'
SR = 44100
VOICES = {'mina': (8, '春日部つむぎ', 1.12, 0.0), 'hakase': (42, 'ちび式じい', 1.32, 0.0), 'takumi': (11, '玄野武宏', 1.12, 0.0),
          'narrator': (11, '玄野武宏', 1.18, 0.0)}  # narrator＝もしも型のナレーション
CREDITS = []
_syn = None


def _load():
    global _syn
    if _syn: return _syn
    try:
        import voicevox_core  # noqa
        ok = os.path.isdir(f'{D}/open_jtalk_dic_utf_8-1.11') and all(os.path.exists(f'{D}/vvms/{n}.vvm') for n in (0, 4, 10))
    except ImportError:
        ok = False
    if not ok:
        subprocess.run(['bash', os.path.join(os.path.dirname(__file__), 'setup_voicevox.sh')], check=True)
    from voicevox_core.blocking import Onnxruntime, OpenJtalk, Synthesizer, VoiceModelFile
    ort = Onnxruntime.load_once(filename=f'{D}/voicevox_onnxruntime-linux-x64-1.17.3/lib/libvoicevox_onnxruntime.so.1.17.3')
    _syn = Synthesizer(ort, OpenJtalk(f'{D}/open_jtalk_dic_utf_8-1.11'))
    for n in (0, 4, 10):
        with VoiceModelFile.open(f'{D}/vvms/{n}.vvm') as m:
            _syn.load_voice_model(m)
    return _syn


def normalize(text):
    """画面の文字 → 読み上げ用の文"""
    t = text.replace('\n', '').replace('…', '、').replace('「', '').replace('」', '').replace('『', '').replace('』', '')
    t = re.sub(r'(\d+)〜(\d+)', r'\1から\2', t)
    t = t.replace('%', 'パーセント').replace('％', 'パーセント').replace('OK', 'オーケー').replace('Tシャツ', 'ティーシャツ')
    t = t.replace('！？', '？').replace('！', '！')
    return t


def synth(text, who):
    """セリフを読み上げた音（44.1kHz・モノラル・-1〜1の配列）を返す"""
    sid, name, speed, pitch = VOICES.get(who, VOICES['hakase'])
    syn = _load()
    q = syn.create_audio_query(normalize(text), sid)
    q.speed_scale = speed; q.pitch_scale = pitch; q.output_stereo = False
    q.pre_phoneme_length = 0.05; q.post_phoneme_length = 0.1
    data = syn.synthesis(q, sid)
    r = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', 'pipe:0', '-ar', str(SR), '-ac', '1', '-f', 'wav', 'pipe:1'],
                       input=data, capture_output=True, check=True)
    with wave.open(io.BytesIO(r.stdout)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float) / 32767
    if name not in CREDITS: CREDITS.append(name)
    return x
