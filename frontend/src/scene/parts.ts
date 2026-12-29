import {
  CanvasTexture,
  Color,
  DoubleSide,
  Mesh,
  MeshBasicMaterial,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  SRGBColorSpace,
  type Texture,
  type WebGLRenderer,
} from "three";

export const RED = new Color("#ff2436");
/** Red ink for a light page. The shaders write it as it is, so it stays in screen values. */
export const INK_RED = new Color().setRGB(0.86, 0.1, 0.18);
export const MONO = '"Red Hat Mono Variable", monospace';

/** Colour, strength, width, height, and place. */
export type Light = [string, number, number, number, number, number, number];

/** A room with a few soft lights, so that metal and paper have something to reflect. */
export function studio(renderer: WebGLRenderer, lights: Light[], walls = "#0b090a"): Texture {
  const room = new Scene();
  room.background = new Color(walls);
  for (const [color, strength, width, height, x, y, z] of lights) {
    const light = new Mesh(
      new PlaneGeometry(width, height),
      new MeshBasicMaterial({ color: new Color(color).multiplyScalar(strength), side: DoubleSide }),
    );
    light.position.set(x, y, z);
    light.lookAt(0, 0, 0);
    room.add(light);
  }
  const generator = new PMREMGenerator(renderer);
  const { texture } = generator.fromScene(room, 0.03);
  generator.dispose();
  return texture;
}

export function pictureOf(canvas: HTMLCanvasElement, renderer: WebGLRenderer): CanvasTexture {
  const picture = new CanvasTexture(canvas);
  picture.colorSpace = SRGBColorSpace;
  picture.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  return picture;
}

function canvasOf(width: number, height: number, paint: (pen: CanvasRenderingContext2D) => void) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const pen = canvas.getContext("2d");
  if (pen) paint(pen);
  return canvas;
}

/** A 0 and a 1 next to each other. Every bit in a scene is one half of this picture. */
export function digits(): CanvasTexture {
  return new CanvasTexture(
    canvasOf(256, 128, (pen) => {
      pen.fillStyle = "#fff";
      pen.font = `700 110px ${MONO}`;
      pen.textAlign = "center";
      pen.textBaseline = "middle";
      pen.fillText("0", 64, 68);
      pen.fillText("1", 192, 68);
    }),
  );
}

/** A soft round glow. */
export function halo(): CanvasTexture {
  return new CanvasTexture(
    canvasOf(128, 128, (pen) => {
      const glow = pen.createRadialGradient(64, 64, 0, 64, 64, 64);
      glow.addColorStop(0, "#ffff");
      glow.addColorStop(0.12, "#fff8");
      glow.addColorStop(0.4, "#fff2");
      glow.addColorStop(1, "#fff0");
      pen.fillStyle = glow;
      pen.fillRect(0, 0, 128, 128);
    }),
  );
}

/** A scale from 0 to 297 mm, the height of an A4 page. */
export function ruler(): HTMLCanvasElement {
  return canvasOf(80, 2048, (pen) => {
    pen.fillStyle = "#17171a";
    pen.fillRect(0, 0, 80, 2048);
    pen.fillStyle = "#e2dcdb";
    pen.font = `500 26px ${MONO}`;
    pen.textAlign = "center";
    for (let mm = 0; mm <= 297; mm++) {
      const y = 24 + (mm / 297) * 2000;
      pen.fillRect(0, y, mm % 10 === 0 ? 32 : mm % 5 === 0 ? 18 : 10, 2.4);
      if (mm % 50 !== 0) continue;
      pen.save();
      pen.translate(56, y + (mm === 0 ? 14 : 0));
      pen.rotate(-Math.PI / 2);
      pen.fillText(String(mm), 0, 8);
      pen.restore();
    }
  });
}

/** Shader code: the shape of a 0 (bit is 0) or a 1 (bit is 1) at a place from 0 to 1. */
export const DIGIT = `
  uniform sampler2D uDigits;
  float digit(vec2 at, float bit) {
    return texture2D(uDigits, vec2((at.x + bit) * 0.5, at.y)).a;
  }
`;

export const randomBit = () => (Math.random() < 0.5 ? 0 : 1);
