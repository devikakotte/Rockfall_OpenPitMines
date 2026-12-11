import "@testing-library/jest-dom/vitest";
import { afterEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";

afterEach(() => { cleanup(); vi.clearAllMocks(); });
// jsdom has no layout: report a fixed size so Recharts' ResponsiveContainer renders its chart
globalThis.ResizeObserver = class { constructor(cb) { this.cb = cb; } observe(el) { this.cb([{ target: el, contentRect: { width: 600, height: 300 } }]); } unobserve() {} disconnect() {} };
window.matchMedia = window.matchMedia || ((q) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
URL.createObjectURL = vi.fn(() => "blob:mock"); URL.revokeObjectURL = vi.fn();
window.scrollTo = vi.fn();
