import { NotEqualStencilFunc, ReplaceStencilOp } from "three";

// Besides its color, each pixel can hold a number, which WebGL calls a stencil.
const TURTLE = 1;

/** Marks each pixel that a material draws as the turtle's. */
export const MARKS_TURTLE = {
  stencilWrite: true,
  stencilRef: TURTLE,
  stencilZPass: ReplaceStencilOp,
};

/** Keeps a material off the turtle's pixels, even where it's in front of it. */
export const SKIPS_TURTLE = {
  stencilWrite: true, // or it wouldn't look at the marks either
  stencilRef: TURTLE,
  stencilFunc: NotEqualStencilFunc,
};
