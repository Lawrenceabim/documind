import {
  ACESFilmicToneMapping,
  AdditiveBlending,
  type Mesh,
  NeutralToneMapping,
  NormalBlending,
  type Object3D,
  PerspectiveCamera,
  Raycaster,
  Scene,
  type Texture,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";
import { clamp, ease, SCAN_SECONDS } from "./math";
import type { Sheet } from "./paper";

export type { Sheet };

/** What a scene shows. It is the same for every scene, so a page can use any of them. */
export type Story = {
  sheets: Sheet[];
  /** Another number starts the search again. 0 means that nobody has asked anything. */
  run: number;
  /** The question is still with the language model. */
  waiting?: boolean;
  /** The words that prove the answer, and the sheet they are on. */
  proof?: { sheet: number; quote: string };
  /** What the laser and the brain write in 0s and 1s, such as the words of the question. */
  words?: string;
};

/** Where the object is on the screen, how much room it gets, and from where we look at it. */
export type View = {
  at: [number, number];
  fit: [number, number];
  size: [number, number];
  yaw: number;
  pitch: number;
  target: [number, number, number];
};

export type Frame = "hero" | "panel";
type Note = { element: HTMLElement; text: HTMLElement; read: (at: Vector3) => string | undefined };

/** The pointer steers for this long after it last moved. */
const STEER = 1200;
const FULL_RATE = 1000 / 60;
const CALM_RATE = 1000 / 30;
/** What browsers and systems call the program that draws when there is no graphics card. */
const NO_CARD = /swiftshader|llvmpipe|basic render/i;

/** The part that all scenes share: size, camera, pointer, labels, and when to draw. */
export abstract class Stage {
  readonly scene = new Scene();
  readonly camera = new PerspectiveCamera(26, 1, 0.1, 60);
  readonly renderer: WebGLRenderer;
  protected story: Story = { sheets: [], run: 0 };
  /** scan: reading every sheet. wait: the model works. open: the answer is there. */
  protected phase: "scan" | "wait" | "open" = "open";
  /** Seconds since the phase began. */
  protected age = 99;
  protected time = 0;
  protected width = 1;
  protected height = 1;
  protected distance = 6;
  protected readonly pointer = new Vector2(9, 9);
  protected readonly look = new Vector2();
  protected readonly ray = new Raycaster();
  protected isInside = false;
  /** How far the reader can turn the scene. */
  protected mostTurn = 1.1;
  /** Pixels at the top that belong to the menu, so nothing in the scene should be there. */
  protected menu = 0;
  private movedAt = Number.NEGATIVE_INFINITY;
  private drag?: number;
  private readonly hasCard: boolean;
  private turn = 0;
  private turnGoal = 0;
  private ratio = Math.min(devicePixelRatio, 1.75);
  private slowFrames = 0;
  protected isMoving = true;
  private isVisible = false;
  private request = 0;
  private drawnAt = 0;
  private aim: View | undefined;
  private readonly notes: Note[] = [];
  private readonly cleanUp: (() => void)[] = [];

  constructor(
    protected readonly host: HTMLElement,
    protected readonly frame: Frame,
    /** On a light page. Light cannot be added to white, so what glows in the dark is ink there. */
    protected readonly isLight: boolean,
  ) {
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.toneMapping = isLight ? NeutralToneMapping : ACESFilmicToneMapping;
    host.append(this.renderer.domElement);
    this.hasCard = !NO_CARD.test(nameOfCard(this.renderer.getContext()));

    const listen = <K extends keyof WindowEventMap>(
      target: Window | HTMLElement,
      name: K,
      react: (event: WindowEventMap[K]) => void,
    ) => {
      target.addEventListener(name, react as EventListener, { passive: true });
      this.cleanUp.push(() => target.removeEventListener(name, react as EventListener));
    };
    // The window and not the canvas, because text can lie on top of the canvas.
    listen(window, "pointermove", (event) => this.onPointer(event));
    listen(host, "pointerdown", (event) => {
      this.drag = event.clientX;
    });
    // The browser cancels a drag when it scrolls, or drags a link or a picture instead.
    for (const end of ["pointerup", "pointercancel"] as const) {
      listen(window, end, () => {
        this.drag = undefined;
      });
    }
    const onShow = () => this.wake();
    document.addEventListener("visibilitychange", onShow);
    this.cleanUp.push(() => document.removeEventListener("visibilitychange", onShow));

    const sizes = new ResizeObserver(() => this.resize());
    sizes.observe(host);
    const views = new IntersectionObserver(([entry]) => {
      this.isVisible = entry?.isIntersecting ?? false;
      this.wake();
    });
    views.observe(host);
    this.cleanUp.push(
      () => sizes.disconnect(),
      () => views.disconnect(),
    );
  }

  protected get glowing() {
    return this.isLight ? NormalBlending : AdditiveBlending;
  }

  protected abstract view(width: number, height: number): View;
  protected abstract update(seconds: number): void;
  /** Called when the sheets or the proof are other ones. */
  protected abstract change(before: Story): void;

  tell(story: Story) {
    const before = this.story;
    this.story = story;
    if (story.run !== before.run && story.run > 0) this.enter(this.isMoving ? "scan" : "open");
    else if (this.phase !== "scan") this.settle();
    this.change(before);
    this.wake();
  }

  setMotion(isOn: boolean) {
    this.isMoving = isOn;
    if (!isOn && this.phase === "scan") this.finishScan();
    this.wake();
  }

  dispose() {
    cancelAnimationFrame(this.request);
    this.request = 0;
    this.isVisible = false;
    for (const undo of this.cleanUp) undo();
    this.scene.traverse((object) => release(object));
    this.renderer.dispose();
    this.renderer.forceContextLoss();
    this.host.replaceChildren();
  }

  /** The pointer is over the scene and moved a moment ago. */
  protected get isSteered() {
    return this.isInside && performance.now() - this.movedAt < STEER;
  }

  /** A small label that points at something in the scene. Without a text it is hidden. */
  protected note(side: string, read: Note["read"]) {
    const element = document.createElement("div");
    const text = document.createElement("span");
    element.className = `scene-note ${side}`;
    element.append(text);
    this.host.append(element);
    this.notes.push({ element, text, read });
  }

  private enter(phase: Stage["phase"]) {
    this.phase = phase;
    this.age = 0;
  }

  private settle() {
    const next = this.story.waiting ? "wait" : "open";
    if (next !== this.phase) this.enter(next);
  }

  private finishScan() {
    this.enter(this.story.waiting ? "wait" : "open");
  }

  private onPointer(event: PointerEvent) {
    const box = this.host.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width;
    const y = (event.clientY - box.top) / box.height;
    this.isInside = x >= 0 && x <= 1 && y >= 0 && y <= 1;
    if (this.drag !== undefined) {
      this.turnGoal = clamp(
        this.turnGoal + (event.clientX - this.drag) * 0.005,
        -this.mostTurn,
        this.mostTurn,
      );
      this.drag = event.clientX;
    }
    if (!this.isInside) return;
    this.pointer.set(x * 2 - 1, 1 - y * 2);
    this.movedAt = performance.now();
    this.wake();
  }

  private resize() {
    const { clientWidth: width, clientHeight: height } = this.host;
    if (!width || !height) return;
    this.width = width;
    this.height = height;
    this.renderer.setPixelRatio(this.ratio);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    const view = this.view(width, height);
    this.aim = view;
    const slope = Math.tan((this.camera.fov * Math.PI) / 360) * 2;
    this.distance = Math.max(
      view.size[1] / (view.fit[1] * slope),
      view.size[0] / (view.fit[0] * slope * this.camera.aspect),
    );
    const [x, y] = view.at;
    this.camera.setViewOffset(width, height, (0.5 - x) * width, (0.5 - y) * height, width, height);
    this.wake();
  }

  private wake() {
    if (this.request || !this.isVisible || document.hidden) return;
    this.drawnAt = performance.now() - FULL_RATE;
    this.request = requestAnimationFrame(this.draw);
  }

  private readonly draw = (now: number) => {
    this.request = 0;
    if (!this.isVisible || document.hidden) return;
    const passed = now - this.drawnAt;
    // Few frames are enough while nothing happens. That leaves the laptop cool.
    const isCalm = this.age > 4 && !this.isSteered;
    if (this.isMoving && passed < (isCalm ? CALM_RATE : FULL_RATE) - 3) {
      this.request = requestAnimationFrame(this.draw);
      return;
    }
    this.drawnAt = now;
    this.adapt(passed, isCalm);

    // Without motion every step is long, so everything is in its place at once.
    const seconds = this.isMoving ? clamp(passed / 1000, 0.001, 0.05) : 9;
    if (this.isMoving) this.time += seconds;
    this.age += this.isMoving ? Math.min(passed / 1000, 0.5) : seconds;
    if (this.phase === "scan" && this.age >= SCAN_SECONDS) this.finishScan();
    this.aimCamera(seconds);
    this.update(seconds);
    this.renderer.render(this.scene, this.camera);
    this.placeNotes();

    // The language model needs the processor. A graphics card draws without it, but on a computer
    // that has none, the scene holds still until the answer is there.
    const isHeld = this.phase === "wait" && this.age > 1.5 && !this.hasCard;
    if (this.isMoving && !isHeld) this.request = requestAnimationFrame(this.draw);
  };

  /** Draws fewer pixels when the computer cannot keep up. */
  private adapt(passed: number, isCalm: boolean) {
    if (isCalm || passed > 400) return;
    this.slowFrames = Math.max(0, this.slowFrames + (passed > 34 ? 1 : -0.5));
    if (this.slowFrames < 40 || this.ratio < 0.8) return;
    this.slowFrames = 0;
    this.ratio *= 0.8;
    this.resize();
  }

  private aimCamera(seconds: number) {
    if (!this.aim) return;
    const { yaw, pitch, target } = this.aim;
    const goal = this.isInside ? this.pointer : { x: 0, y: 0 };
    this.look.set(ease(this.look.x, goal.x, 3, seconds), ease(this.look.y, goal.y, 3, seconds));
    this.turn = ease(this.turn, this.turnGoal, 6, seconds);
    const around = yaw + this.look.x * 0.13 + this.turn;
    const above = clamp(pitch + this.look.y * 0.09, 0.02, 1.4);
    this.camera.position
      .set(Math.sin(around) * Math.cos(above), Math.sin(above), Math.cos(around) * Math.cos(above))
      .multiplyScalar(this.distance)
      .add(new Vector3(...target));
    this.camera.lookAt(...target);
    this.camera.updateMatrixWorld();
  }

  private placeNotes() {
    const at = new Vector3();
    for (const { element, text, read } of this.notes) {
      const words = read(at);
      element.classList.toggle("on", words !== undefined);
      if (words === undefined) continue;
      if (text.textContent !== words) text.textContent = words;
      at.project(this.camera);
      const x = ((at.x + 1) / 2) * this.width;
      const y = ((1 - at.y) / 2) * this.height;
      element.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
      // Near an edge the label moves back inside, so its words are never cut off.
      const start = x + text.offsetLeft;
      const over = Math.max(start + text.offsetWidth + 8 - this.width, 0);
      const down = Math.max(this.menu + 8 - y - text.offsetTop, 0);
      text.style.translate = `${Math.max(-over, 8 - start).toFixed(1)}px ${down.toFixed(1)}px`;
    }
  }
}

function nameOfCard(gl: WebGLRenderingContext | WebGL2RenderingContext): string {
  const info = gl.getExtension("WEBGL_debug_renderer_info");
  return String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER));
}

/** Frees the memory on the graphics card. The browser does not do that by itself. */
export function release(...objects: Object3D[]) {
  for (const object of objects) {
    const { geometry, material } = object as Partial<Mesh>;
    geometry?.dispose();
    for (const look of [material ?? []].flat()) {
      if ("map" in look) (look.map as Texture | null)?.dispose();
      look.dispose();
    }
  }
}
