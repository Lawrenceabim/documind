import { useEffect, useRef, useState } from "react";
import { useSetting } from "../lib/settings";
import type { Frame, Stage, Story } from "../scene/stage";

/** The 3D code is large, so a page only loads it when it shows a scene. */
const SCENES = {
  laser: () => import("../scene/laser").then((file) => file.Laser),
  mind: () => import("../scene/mind").then((file) => file.Mind),
  scanner: () => import("../scene/scanner").then((file) => file.Scanner),
};

/** The scenes draw text themselves, so the letters have to be there first. */
const FONTS = ['430 31px "Saira Variable"', '700 25px "Red Hat Mono Variable"'];

type Props = { kind: keyof typeof SCENES; story: Story; frame?: Frame };

/** A picture that moves. All it says is also on the page as text, so screen readers skip it. */
export function Scene({ kind, story, frame = "panel" }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<Stage>(undefined);
  const latest = useRef(story);
  const [motion] = useSetting("motion");
  const [theme] = useSetting("theme");
  const isMoving = motion === "on" && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  const moving = useRef(isMoving);
  const [isReady, setReady] = useState(false);
  latest.current = story;
  moving.current = isMoving;

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    let isGone = false;
    const start = async () => {
      try {
        const [Kind] = await Promise.all([
          SCENES[kind](),
          ...FONTS.map((font) => document.fonts.load(font)),
        ]);
        if (isGone) return;
        stage.current = new Kind(element, frame, theme === "light");
        stage.current.setMotion(moving.current);
        stage.current.tell(latest.current);
        setReady(true);
      } catch (error) {
        console.warn("This browser cannot show the 3D scene.", error);
      }
    };
    // Shortly before it scrolls into view
    const near = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return;
        near.disconnect();
        start();
      },
      { rootMargin: "400px" },
    );
    near.observe(element);
    return () => {
      isGone = true;
      near.disconnect();
      stage.current?.dispose();
      stage.current = undefined;
      setReady(false);
    };
  }, [kind, frame, theme]);

  useEffect(() => stage.current?.setMotion(isMoving), [isMoving]);
  useEffect(() => stage.current?.tell(story), [story]);

  return <div ref={host} className={`scene ${isReady ? "ready" : ""}`} aria-hidden="true" />;
}
