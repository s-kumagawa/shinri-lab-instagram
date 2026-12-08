#!/bin/bash
# VOICEVOX CORE（音声合成）を /opt/voicevox に入れる。何度実行しても同じ結果になる（入っていれば何もしない）。
# 使う声：春日部つむぎ（0.vvm）、玄野武宏（4.vvm）、ちび式じい（10.vvm）。利用規約：VOICEVOX 音声モデル利用規約と各キャラクターの規約
# （生成した音声を使うときは「VOICEVOX:キャラ名」のクレジットが必要。tools/build.py がキャプションに自動で入れる）
set -e
D=/opt/voicevox; B=https://github.com/VOICEVOX; CORE=0.16.4; ORT=1.17.3
mkdir -p $D/vvms $D/dl
python3 -c "import voicevox_core" 2>/dev/null || {
  W=voicevox_core-$CORE-cp310-abi3-manylinux_2_34_x86_64.whl
  curl -sSfL --retry 4 -o $D/dl/$W $B/voicevox_core/releases/download/$CORE/$W
  python3 -m pip install -q $D/dl/$W
}
[ -f $D/voicevox_onnxruntime-linux-x64-$ORT/lib/libvoicevox_onnxruntime.so.$ORT ] || {
  curl -sSfL --retry 4 -o $D/dl/ort.tgz $B/onnxruntime-builder/releases/download/voicevox_onnxruntime-$ORT/voicevox_onnxruntime-linux-x64-$ORT.tgz
  tar xzf $D/dl/ort.tgz -C $D
}
[ -d $D/open_jtalk_dic_utf_8-1.11 ] || {
  curl -sSfL --retry 4 -o $D/dl/dic.tgz https://github.com/r9y9/open_jtalk/releases/download/v1.11.1/open_jtalk_dic_utf_8-1.11.tar.gz
  tar xzf $D/dl/dic.tgz -C $D
}
for n in 0 4 10; do
  [ -s $D/vvms/$n.vvm ] || curl -sSfL --retry 4 -o $D/vvms/$n.vvm $B/voicevox_vvm/releases/download/$CORE/$n.vvm
done
rm -rf $D/dl
echo "voicevox ok"
