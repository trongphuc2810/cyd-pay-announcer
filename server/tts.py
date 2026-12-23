"""TTS: ElevenLabs (voice/model lay tu config.json), fallback edge-tts vi-VN."""
import asyncio, json, os, sys, time

import requests

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
import env as envmod

CFG_PATH = os.path.join(BASE, "config.json")


def cfg():
    return json.load(open(CFG_PATH))


def _log(*a):
    print("[tts]", *a, flush=True)


def eleven_stream(text, out_path, voice_id, models, key, timeout=20):
    for model in models:
        url = "https://api.elevenlabs.io/v1/text-to-speech/%s/stream?output_format=mp3_44100_128" % voice_id
        try:
            r = requests.post(url, headers={"xi-api-key": key, "Content-Type": "application/json"},
                              json={"text": text, "model_id": model,
                                    "voice_settings": {"stability": 0.4, "similarity_boost": 0.75,
                                                       "style": 0.25, "use_speaker_boost": True}},
                              stream=True, timeout=timeout)
            if r.status_code != 200:
                _log("elevenlabs model", model, "http", r.status_code, r.text[:120])
                continue
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(4096):
                    if chunk:
                        f.write(chunk)
            if os.path.getsize(out_path) > 1200:
                return True
            _log("elevenlabs model", model, "file qua nho")
        except Exception as e:
            _log("elevenlabs model", model, "loi", type(e).__name__, str(e)[:100])
    return False


async def edge_synth(text, out_path, voice):
    import edge_tts
    c = edge_tts.Communicate(text, voice)
    await c.save(out_path)
    return os.path.exists(out_path) and os.path.getsize(out_path) > 1200


async def synth(text, out_path):
    """Sinh MP3; tra True neu thanh cong. Thu ElevenLabs -> edge-tts."""
    c = cfg()
    if c.get("tts", "elevenlabs") == "elevenlabs":
        key = envmod.env("ELEVENLABS_API_KEY")
        if key:
            models = [c.get("model", "eleven_v4_turbo")] + list(c.get("model_fallbacks", []))
            ok = await asyncio.to_thread(eleven_stream, text, out_path, c.get("voice_id", ""), models, key)
            if ok:
                return True
        else:
            _log("khong co ELEVENLABS_API_KEY -> dung edge-tts")
    try:
        return await edge_synth(text, out_path, c.get("edge_voice", "vi-VN-HoaiMyNeural"))
    except Exception as e:
        _log("edge-tts loi", type(e).__name__, str(e)[:120])
        return False
