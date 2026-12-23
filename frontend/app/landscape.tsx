import { useEffect, useRef } from "react";

// Deterministic, locally drawn landscape. No external images or requests.
export function Landscape() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const ctx = ref.current!.getContext("2d")!;
    let seed = 117;
    const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
    const w = 1000,
      h = 1400;
    ctx.scale(1.4, 1.4);
    function gradient(top: number, bottom: number, a: string, b: string) {
      const g = ctx.createLinearGradient(0, top, 0, bottom);
      g.addColorStop(0, a);
      g.addColorStop(1, b);
      return g;
    }
    ctx.fillStyle = gradient(0, 680, "#94bdba", "#ffe6b5");
    ctx.fillRect(0, 0, w, h);
    const glow = ctx.createRadialGradient(600, 385, 40, 600, 385, 500);
    glow.addColorStop(0, "#ffdda1");
    glow.addColorStop(1, "#fff7cc00");
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, w, 950);
    ctx.fillStyle = "#ffface";
    ctx.beginPath();
    ctx.arc(600, 385, 105, 0, 7);
    ctx.fill();
    function pine(x: number, y: number, size: number) {
      ctx.beginPath();
      ctx.moveTo(x, y - size);
      for (const dir of [-1, 1]) {
        ctx.moveTo(x, y - size);
        for (let j = 1; j <= 22; j++) {
          const b = (size * j) / 22;
          ctx.lineTo(x + dir * b * (0.09 + rand() * 0.075), y - size + b);
          ctx.lineTo(x + dir * b * (0.02 + rand() * 0.06), y - size + b * 0.94);
        }
        ctx.lineTo(x, y);
        ctx.lineTo(x, y - size);
      }
      ctx.fill();
    }
    function ridge(
      height: (x: number) => number,
      color: string,
      fade: string,
      trees: number,
      rough: number,
    ) {
      const wave = Array.from({ length: 10 }, () => rand() * 7);
      const top = (x: number) =>
        height(x) +
        wave.reduce(
          (a, p, i) => a + Math.sin(x * 0.014 * 2 ** i + p) * rough * 0.57 ** i,
          0,
        );
      ctx.fillStyle = gradient(top(500) - 100, top(500) + 150, color, fade);
      ctx.beginPath();
      ctx.moveTo(0, h);
      for (let x = 0; x <= w; x++) ctx.lineTo(x, top(x));
      ctx.lineTo(w, h);
      ctx.fill();
      if (trees)
        for (let x = 0; x <= w; x += 0.65 + rand() * trees * 0.085)
          pine(x, top(x) + 3, trees * (0.25 + rand()));
    }
    ridge((x) => 410 + 85 * Math.sin(x / 190 - 1), "#ddbc89", "#ffe3ac", 0, 16);
    ridge((x) => 510 + 86 * Math.sin(x / 163 - 2), "#acac88", "#ffdda4", 0, 19);
    ridge(
      (x) => 575 + 65 * Math.sin(x / 210 + 0.4),
      "#7d9a82",
      "#e6ce99",
      9,
      13,
    );
    ridge(
      (x) => 635 + 120 * Math.sin(x / 300 - 0.65),
      "#4e8376",
      "#b9c8a1",
      18,
      9,
    );
    ridge((x) => 735 + 82 * Math.cos(x / 245 - 1), "#326b63", "#91b195", 27, 9);
    ridge((x) => 795 + 80 * Math.sin(x / 360), "#23574f", "#538671", 37, 6);
    const lake = 888;
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, lake, w, h - lake);
    ctx.clip();
    ctx.translate(0, 2 * lake);
    ctx.scale(1, -1);
    ctx.globalAlpha = 0.72;
    ctx.drawImage(ref.current!, 0, 0, w, h);
    ctx.restore();
    ctx.fillStyle = gradient(lake, 1100, "#fce4aeaa", "#79ac9f");
    ctx.fillRect(0, lake, w, h - lake);
    for (let i = 0; i < 2300; i++) {
      const x = rand() * w;
      ctx.fillStyle =
        Math.abs(x - 600) < rand() * 120 ? "#fff2bba6" : "#fdfad733";
      ctx.fillRect(x, lake + rand() * 240, rand() * 45, rand() * 2);
    }
    ridge(
      (x) => 945 + 210 * Math.sin(x / 380 - 0.35),
      "#153f38",
      "#245449",
      89,
      5,
    );
    ridge(
      (x) => 1075 + 180 * Math.sin(x / 240 - 0.24),
      "#092e2b",
      "#103c34",
      130,
      10,
    );
    ctx.fillStyle = "#0c3430";
    for (let i = 0; i < 19; i++) {
      const x = rand() * 185;
      pine(x, 1040 + x * 0.65, 125 + rand() * 285);
    }
    for (let i = 0; i < 12; i++) {
      const x = rand() * 145;
      pine(w - x, 1030 + x * 0.8, 120 + rand() * 185);
    }
    ctx.fillStyle = gradient(950, h, "#052d2700", "#072d28");
    ctx.fillRect(0, 950, w, 450);
    ctx.strokeStyle = "#294942";
    ctx.lineWidth = 3;
    for (const [x, y, s] of [
      [288, 290, 20],
      [337, 254, 13],
      [385, 277, 16],
      [309, 223, 8],
      [205, 266, 11],
    ]) {
      ctx.beginPath();
      ctx.moveTo(x - s, y - s * 0.35);
      ctx.quadraticCurveTo(x - s / 3, y - s / 2, x, y + s * 0.2);
      ctx.quadraticCurveTo(x + s / 3, y - s * 0.6, x + s, y - s * 0.65);
      ctx.stroke();
    }
    const pixels = ctx.getImageData(0, 0, 1400, 1960);
    for (let i = 0; i < pixels.data.length; i += 4) {
      const noise = (rand() - 0.5) * 14;
      for (let j = 0; j < 3; j++) pixels.data[i + j] += noise;
    }
    ctx.putImageData(pixels, 0, 0);
  }, []);
  return (
    <canvas
      ref={ref}
      width={1400}
      height={1960}
      className="absolute inset-0 w-full h-full object-cover"
      aria-hidden
    />
  );
}
