// スマホのマイクの音を 16kHz・16bit に変換して、512サンプル（32ms）ずつメインスレッドへ渡す。
class Downsampler extends AudioWorkletProcessor {
  constructor() {
    super();
    this.ratio = sampleRate / 16000;                 // sampleRate は AudioWorklet のグローバル（多くのスマホは 48000）
    this.taps = Math.max(1, Math.round(this.ratio)); // 間引く前に、この数のサンプルを平均して高い音を落とす
    this.hist = new Float32Array(this.taps);
    this.h = 0;
    this.sum = 0;
    this.prev = 0;  // 1つ前の平均した値（補間用）
    this.pos = 0;   // 次に取り出す位置（端数あり）
    this.out = new Int16Array(512);
    this.n = 0;
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      this.sum += ch[i] - this.hist[this.h];
      this.hist[this.h] = ch[i];
      this.h = (this.h + 1) % this.taps;
      const cur = this.sum / this.taps;
      // pos が [i-1, i] の間に入っていたら、そこを線形補間して1サンプル出す
      while (this.pos <= i) {
        const frac = this.pos - (i - 1);
        let v = this.prev + (cur - this.prev) * frac;
        v = Math.max(-1, Math.min(1, v));
        this.out[this.n++] = v < 0 ? v * 0x8000 : v * 0x7fff;
        if (this.n === 512) {
          this.port.postMessage(this.out.buffer, [this.out.buffer]);
          this.out = new Int16Array(512);
          this.n = 0;
        }
        this.pos += this.ratio;
      }
      this.prev = cur;
    }
    this.pos -= ch.length;
    return true;
  }
}
registerProcessor("downsampler", Downsampler);
