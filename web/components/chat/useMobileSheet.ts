"use client";

import { type RefObject, useEffect } from "react";

const KEYBOARD_MIN_HEIGHT = 120;

function lockPage() {
  const { body } = document;
  const top = window.scrollY;
  const shell = document.querySelector<HTMLElement>(".app-shell");
  body.style.cssText = `position: fixed; inset: -${top}px 0 auto; width: 100%`;
  if (shell) shell.inert = true;
  return () => {
    body.style.cssText = "";
    if (shell) shell.inert = false;
    window.scrollTo(0, top);
  };
}

function followKeyboard(sheet: HTMLElement, viewport: VisualViewport) {
  const fit = () => {
    const keyboard = viewport.scale === 1 && window.innerHeight - viewport.height > KEYBOARD_MIN_HEIGHT;
    sheet.toggleAttribute("data-keyboard", keyboard);
    sheet.style.setProperty("--sheet-top", `${viewport.offsetTop}px`);
    sheet.style.setProperty("--sheet-height", `${viewport.height}px`);
  };
  fit();
  viewport.addEventListener("resize", fit);
  viewport.addEventListener("scroll", fit);
  return () => {
    viewport.removeEventListener("resize", fit);
    viewport.removeEventListener("scroll", fit);
    sheet.removeAttribute("data-keyboard");
  };
}

export function useMobileSheet(sheet: RefObject<HTMLElement | null>, active: boolean) {
  useEffect(() => (active ? lockPage() : undefined), [active]);
  useEffect(() => {
    if (!active || !sheet.current || !window.visualViewport) return;
    return followKeyboard(sheet.current, window.visualViewport);
  }, [active, sheet]);
}
