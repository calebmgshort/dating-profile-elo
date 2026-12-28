import FavoriteIcon from "@mui/icons-material/Favorite";
import SwapHorizIcon from "@mui/icons-material/SwapHoriz";
import Box from "@mui/material/Box";
import { keyframes } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import { forwardRef, type ReactNode, useImperativeHandle, useRef, useState } from "react";

import { swipeOutcome } from "../flip";

/** How far a drag has to go before it counts, in pixels. */
const THRESHOLD = 90;
/** Before this, a press could still be a tap or a scroll. */
const SLOP = 8;
const OUT_MS = 200;

const wobble = keyframes`
  0%, 100% { transform: translateX(0) rotate(0); }
  25% { transform: translateX(12px) rotate(2deg); }
  60% { transform: translateX(-8px) rotate(-1deg); }
`;

const comeForward = keyframes`
  from { transform: scale(0.95); opacity: 0.6; }
  to { transform: scale(1); opacity: 1; }
`;

export interface SwipeCardHandle {
  /** Animate the card off to one side, as a swipe would. */
  swipe: (direction: "left" | "right") => void;
  /** Shake the card: what it does when a swipe right isn't allowed yet. */
  wobble: () => void;
}

/** A card you can drag sideways. Left calls `onLeft` once the card is off
 *  screen; right calls `onRight` if `canRight`, and otherwise springs back
 *  with a wobble and calls `onRightRefused`. Taps still reach the card (the
 *  photo's halves page through the album); a click after a drag doesn't. */
const SwipeCard = forwardRef<
  SwipeCardHandle,
  {
    children: ReactNode;
    canRight: boolean;
    disabled?: boolean;
    /** `byGesture`: dragged, rather than sent by a button through `swipe`. */
    onLeft: (byGesture: boolean) => void;
    onRight: (byGesture: boolean) => void;
    onRightRefused: () => void;
    /** A drag has started or ended, so the card behind can show. */
    onDragging?: (dragging: boolean) => void;
    /** On top of the pair: it eases forward each time it gets there. */
    front: boolean;
  }
>(function SwipeCard({ children, canRight, disabled, onLeft, onRight, onRightRefused, onDragging, front }, ref) {
  const reduceMotion = useMediaQuery("(prefers-reduced-motion: reduce)");
  const [dx, setDx] = useState(0);
  const [animating, setAnimating] = useState(false);
  const [wobbling, setWobbling] = useState(false);
  const el = useRef<HTMLDivElement | null>(null);
  const press = useRef<{ x: number; y: number; id: number; mode: "undecided" | "drag" | "scroll" } | null>(null);
  const dragged = useRef(false);

  // A card sent left comes back as the one behind. One sent right is the
  // vote, so it stays gone until the next pair replaces it.
  const flyOut = (direction: "left" | "right", then: () => void) => {
    const settle = () => {
      if (direction === "left") setDx(0);
      onDragging?.(false);
      then();
    };
    if (reduceMotion) {
      settle();
      return;
    }
    onDragging?.(true);
    setAnimating(true);
    setDx(direction === "left" ? -window.innerWidth : window.innerWidth);
    window.setTimeout(() => {
      setAnimating(false);
      settle();
    }, OUT_MS);
  };

  // Not by remounting: the card would lose its place in the album.
  const shake = () => {
    setWobbling(true);
    window.setTimeout(() => setWobbling(false), 400);
  };

  const refuse = () => {
    setAnimating(true);
    setDx(0);
    window.setTimeout(() => setAnimating(false), OUT_MS);
    onDragging?.(false);
    shake();
    onRightRefused();
  };

  const release = (direction: "left" | "right" | null, byGesture: boolean) => {
    if (direction === "left") flyOut("left", () => onLeft(byGesture));
    else if (direction === "right" && canRight) flyOut("right", () => onRight(byGesture));
    else if (direction === "right") refuse();
    else {
      setAnimating(true);
      setDx(0);
      window.setTimeout(() => setAnimating(false), OUT_MS);
      onDragging?.(false);
    }
  };

  useImperativeHandle(ref, () => ({
    swipe: (direction) => release(direction, false),
    wobble: shake,
  }));

  const onPointerDown = (e: React.PointerEvent) => {
    if (disabled || animating || (e.pointerType === "mouse" && e.button !== 0)) return;
    press.current = { x: e.clientX, y: e.clientY, id: e.pointerId, mode: "undecided" };
    dragged.current = false;
  };

  const onPointerMove = (e: React.PointerEvent) => {
    const p = press.current;
    if (!p || p.id !== e.pointerId || p.mode === "scroll") return;
    const moveX = e.clientX - p.x;
    const moveY = e.clientY - p.y;
    if (p.mode === "undecided") {
      if (Math.abs(moveX) < SLOP && Math.abs(moveY) < SLOP) return;
      if (Math.abs(moveY) > Math.abs(moveX)) {
        p.mode = "scroll";
        return;
      }
      p.mode = "drag";
      dragged.current = true;
      // Only now: capturing on press would send a tap's click to this
      // element instead of the photo half that was tapped.
      el.current?.setPointerCapture(e.pointerId);
      onDragging?.(true);
    }
    setDx(moveX);
  };

  const onPointerEnd = (e: React.PointerEvent) => {
    const p = press.current;
    if (!p || p.id !== e.pointerId) return;
    press.current = null;
    if (p.mode !== "drag") return;
    release(e.type === "pointercancel" ? null : swipeOutcome(e.clientX - p.x, THRESHOLD), true);
  };

  const progress = Math.max(-1, Math.min(1, dx / THRESHOLD));
  const hint = { position: "absolute", top: 24, zIndex: 2, pointerEvents: "none", color: "common.white" } as const;

  return (
    <Box
      ref={el}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerEnd}
      onPointerCancel={onPointerEnd}
      onClickCapture={(e) => {
        if (dragged.current) {
          e.stopPropagation();
          e.preventDefault();
          dragged.current = false;
        }
      }}
      onDragStart={(e) => e.preventDefault()}
      sx={{
        position: "relative",
        width: "100%",
        maxWidth: 380,
        touchAction: "pan-y",
        userSelect: "none",
        cursor: disabled ? undefined : "grab",
        transform: `translateX(${dx}px) rotate(${dx / 24}deg)`,
        transition: animating ? `transform ${OUT_MS}ms ease-out` : "none",
        // Set again each time it comes to the front, which replays it.
        "@media (prefers-reduced-motion: no-preference)": front ? { animation: `${comeForward} 180ms ease-out` } : {},
      }}
    >
      <Box sx={{ "@media (prefers-reduced-motion: no-preference)": wobbling ? { animation: `${wobble} 400ms ease-in-out` } : {} }}>
        {children}
      </Box>
      {/* What letting go would do. */}
      <Box sx={{ ...hint, left: 20, opacity: Math.max(0, progress) * (canRight ? 1 : 0.4) }}>
        <FavoriteIcon sx={{ fontSize: 72, color: "#ff4f81", filter: "drop-shadow(0 2px 6px rgba(0,0,0,0.4))" }} />
      </Box>
      <Box sx={{ ...hint, right: 20, opacity: Math.max(0, -progress) }}>
        <SwapHorizIcon sx={{ fontSize: 72, filter: "drop-shadow(0 2px 6px rgba(0,0,0,0.4))" }} />
      </Box>
    </Box>
  );
});

export default SwipeCard;
