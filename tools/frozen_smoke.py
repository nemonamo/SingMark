"""Offline packaged-app smoke: real Qt playback, waveform and worker process."""
def main():
    import json, math, os, struct, subprocess, sys, tempfile, time, wave
    from pathlib import Path
    from runtime_paths import APP_ROOT, ASSET_ROOT, worker_command
    from PySide6.QtWidgets import QApplication
    from PySide6.QtTest import QTest
    from PySide6.QtMultimedia import QMediaPlayer
    from app import PracticeWindow
    import torch, torchaudio, soundfile, yt_dlp
    from demucs.pretrained import get_model
    from demucs.htdemucs import HTDemucs
    report=Path(sys.argv[sys.argv.index('--smoke-test')+1])
    app=QApplication([])
    result={"frozen":bool(getattr(sys,'frozen',False)),"torch":torch.__version__,"cuda":torch.cuda.is_available()}
    with tempfile.TemporaryDirectory() as temp:
        folder=Path(temp)
        audio=folder/'tone.wav'
        with wave.open(str(audio),'wb') as out:
            out.setparams((1,2,16000,0,'NONE','not compressed'))
            out.writeframes(b''.join(struct.pack('<h',int(2000*math.sin(i*2*math.pi*440/16000))) for i in range(48000)))
        window=PracticeWindow(folder/'session.json',restore=False,auto_separate=False)
        window.output.setMuted(True)
        window.show()
        window.load_audio(audio)
        until=time.monotonic()+20
        while (not window.duration or not window.timeline.peaks) and time.monotonic()<until:
            QTest.qWait(50)
        assert window.duration and window.timeline.peaks,'Audio/waveform unavailable'
        window.play()
        until=time.monotonic()+5
        while window.player.position()<100 and time.monotonic()<until: QTest.qWait(50)
        assert window.player.position()>=100,'Playback failed'
        assert not window.windowIcon().isNull(),'Missing icon'
        result.update(duration=window.duration,waveform_peaks=len(window.timeline.peaks),playback=True,icon=True)
        exe,args=worker_command('youtube_audio')
        child=subprocess.run([exe,*args,'--help'],capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        assert child.returncode==0,(child.stdout,child.stderr)
        result['worker']=True
        assert (ASSET_ROOT/'demucs'/'remote'/'htdemucs.yaml').is_file(),'Missing Demucs model manifest'
        from practice import Segment
        window.player.pause()
        window.project.segments = [Segment(str(i),i*10000,(i+1)*10000) for i in range(3)]
        window.select_segment(window.project.segments[0].id)
        window.duration = 90000
        window.end_edit.setText('40')
        window.commit_range()
        assert [(s.start,s.end) for s in window.project.segments] == [(0,40000),(40000,50000),(50000,60000)]
        window.undo_time_or_notes()
        assert [(s.start,s.end) for s in window.project.segments] == [(0,10000),(10000,20000),(20000,30000)]
        window.undo_time_or_notes(True)
        assert window.project.segments[-1].end == 60000
        result['ripple_edit_and_undo'] = True
        window.close()
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
