#!/bin/bash
# Test media for the Synchron combination matrix. 8 s each.
# Dub audio: low noise + a 1 kHz beep at 2.00 s and 6.00 s (used to measure where the dub lands).
set -e
M=${1:-/tmp/matrix/media}; mkdir -p "$M"; cd "$M"
F="ffmpeg -v error -y"
BEEP="if(between(t,2,2.05)+between(t,6,6.05),0.8*sin(2*PI*1000*t),0.003*(random(0)-0.5))"
TONE="0.2*sin(2*PI*300*t)"     # original video audio: steady tone, no beeps

base() { # layout rate fmt out
  local n; n=$(ffprobe -v error -f lavfi -i "anullsrc=cl=$1" -show_entries stream=channels -of csv=p=0 2>/dev/null || echo 2)
  local e=""; for ((i=0;i<n;i++)); do e+="${e:+|}$BEEP"; done
  $F -f lavfi -i "aevalsrc=exprs='$e':s=$2:d=8:c=$1" -c:a "$3" "$4"
}
base stereo 48000 pcm_s16le src_20.wav
base mono 44100 pcm_s16le src_mono.wav
base "5.1(side)" 48000 pcm_s24le src_51.wav
base 7.1 48000 pcm_s24le src_71.wav
base stereo 96000 pcm_s24le src_96k.wav
base stereo 22050 pcm_s16le src_22k.wav
base stereo 32000 pcm_s16le src_32k.wav

# ---------- dubs
D=dubs; mkdir -p $D
$F -i src_20.wav -c:a libmp3lame -b:a 192k -ar 44100 $D/mp3_stereo.mp3
$F -i src_mono.wav -c:a libmp3lame -b:a 96k $D/mp3_mono_44k.mp3
$F -i src_32k.wav -c:a libmp3lame -b:a 128k $D/mp3_32k.mp3
$F -i src_20.wav -c:a mp2 -b:a 224k $D/mp2_stereo.mp2
$F -i src_20.wav -c:a aac -b:a 192k $D/aac_stereo.m4a
$F -i src_51.wav -c:a aac -b:a 384k $D/aac_51.m4a
$F -i src_20.wav -c:a aac -b:a 160k -f adts $D/aac_adts.aac
$F -i src_22k.wav -c:a aac -b:a 64k $D/aac_22k.m4a
$F -i src_20.wav -c:a ac3 -b:a 192k $D/ac3_stereo.ac3
$F -i src_51.wav -c:a ac3 -b:a 448k $D/ac3_51.ac3
$F -i src_51.wav -c:a eac3 -b:a 640k -f eac3 $D/eac3_51.eac3
$F -i src_20.wav -c:a eac3 -b:a 224k -f eac3 $D/eac3_stereo.eac3
$F -i src_51.wav -c:a dca -strict -2 -b:a 1509k $D/dts_51.dts
$F -i src_51.wav -c:a truehd -strict -2 -f truehd $D/truehd_51.thd
$F -i src_20.wav -c:a flac $D/flac_stereo.flac
$F -i src_51.wav -c:a flac $D/flac_51.flac
$F -i src_71.wav -c:a flac $D/flac_71.flac
$F -i src_96k.wav -c:a flac $D/flac_96k_24bit.flac
cp src_20.wav $D/wav_pcm16.wav
cp src_51.wav $D/wav_51_24bit.wav
cp src_mono.wav $D/wav_mono_44k.wav
$F -i src_71.wav -c:a pcm_s24le $D/wav_71.wav
$F -i src_20.wav -c:a pcm_f32le $D/wav_float32.wav
$F -i src_20.wav -c:a pcm_u8 $D/wav_8bit.wav
$F -i src_20.wav -c:a pcm_s16be $D/aiff_stereo.aiff
cp $D/aiff_stereo.aiff $D/aif_stereo.aif
$F -i src_20.wav -c:a libopus -b:a 128k $D/opus_stereo.opus
$F -i src_51.wav -c:a libopus -b:a 256k -mapping_family 1 -ch_layout 5.1 $D/opus_51.opus
$F -i src_20.wav -c:a libvorbis -q:a 5 $D/vorbis_stereo.ogg
$F -i src_20.wav -c:a wmav2 -b:a 128k $D/wma_stereo.wma
$F -i src_20.wav -c:a wavpack $D/wavpack_stereo.wv
$F -i src_20.wav -c:a tta $D/tta_stereo.tta
$F -i src_20.wav -c:a alac $D/alac_stereo.m4a
$F -i src_51.wav -c:a ac3 -b:a 448k $D/mka_ac3_51.mka
# mka with two audio tracks (the first is the dub)
$F -i src_20.wav -f lavfi -i "sine=200:d=8" -map 0 -map 1 -c:a ac3 -b:a 192k $D/mka_two_tracks.mka
# video files used as the dub
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v libx264 -preset ultrafast -c:a aac -shortest $D/vid_mp4_aac.mp4
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_51.wav -c:v libx264 -preset ultrafast -c:a ac3 -b:a 448k -shortest $D/vid_mkv_ac3_51.mkv
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v mpeg2video -c:a mp2 -shortest $D/vid_ts_mp2.ts
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v mpeg4 -c:a libmp3lame -shortest $D/vid_avi_mp3.avi
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v libvpx-vp9 -deadline realtime -cpu-used 8 -c:a libopus -shortest $D/vid_webm_opus.webm
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v wmv2 -c:a wmav2 -shortest $D/vid_wmv.wmv
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -i src_20.wav -c:v libx264 -preset ultrafast -c:a ac3 -shortest $D/vid_m2ts_ac3.m2ts
# dub that does not start at 0 (delayed audio inside the container)
$F -f lavfi -i "testsrc=d=8:s=320x240:r=25" -itsoffset 0.5 -i src_20.wav -c:v libx264 -preset ultrafast -c:a aac -shortest $D/vid_audio_delayed_500ms.mp4

# ---------- videos (8 s, original audio = steady tone)
V=videos; mkdir -p $V
TS="testsrc=d=8:s=320x240"
ORIG="aevalsrc=exprs='$TONE|$TONE':s=48000:d=8"
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a aac -shortest $V/mp4_h264_aac.mp4
$F -f lavfi -i "$TS:r=25" -c:v libx264 -preset ultrafast $V/mp4_no_audio.mp4
$F -f lavfi -i "$TS:r=24000/1001" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a aac -shortest $V/mp4_23976.mp4
$F -f lavfi -i "$TS:r=30000/1001" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a aac -shortest $V/mp4_2997.mp4
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libx265 -preset ultrafast -x265-params log-level=error -tag:v hvc1 -c:a aac -shortest $V/mp4_hevc.mp4
cp $V/mp4_h264_aac.mp4 $V/m4v_h264.m4v
printf '1\n00:00:01,000 --> 00:00:03,000\nhello\n' > /tmp/sub.srt
$F -f lavfi -i "$TS:r=25" -f lavfi -i "aevalsrc=exprs='$TONE|$TONE|$TONE|$TONE|$TONE|$TONE':c=5.1:s=48000:d=8" -f lavfi -i "$ORIG" -i /tmp/sub.srt \
   -map 0 -map 1 -map 2 -map 3 -c:v libx264 -preset ultrafast -c:a:0 ac3 -c:a:1 aac -c:s subrip -shortest $V/mkv_2audio_subs.mkv
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a pcm_s16le -shortest $V/mov_h264_pcm.mov
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v mpeg4 -c:a libmp3lame -shortest $V/avi_mpeg4_mp3.avi
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a mp2 -shortest $V/ts_h264_mp2.ts
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libx264 -preset ultrafast -c:a ac3 -shortest $V/m2ts_h264_ac3.m2ts
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v libvpx-vp9 -deadline realtime -cpu-used 8 -c:a libopus -shortest $V/webm_vp9_opus.webm
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v wmv2 -c:a wmav2 -shortest $V/wmv_wmv2_wma.wmv
$F -f lavfi -i "$TS:r=25" -f lavfi -i "$ORIG" -c:v mpeg2video -c:a mp2 -shortest $V/mpg_mpeg2_mp2.mpg
cp $V/mpg_mpeg2_mp2.mpg $V/mpeg_mpeg2_mp2.mpeg
echo "media ready: $(ls $D | wc -l) dubs, $(ls $V | wc -l) videos"
