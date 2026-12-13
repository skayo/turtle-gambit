import {
  EqualStencilFunc,
  GreaterDepth,
  NotEqualStencilFunc,
  ReplaceStencilOp,
} from "three";

// Besides its color, each pixel can hold a number, which WebGL calls a stencil.
const NOTHING = 0;
const IN_SIGHT = 0b01;
const HIDDEN = 0b10;

/** Marks each pixel where the turtle is in sight. */
export const MARKS_IN_SIGHT = {
  stencilWrite: true,
  stencilRef: IN_SIGHT,
  stencilZPass: ReplaceStencilOp,
};

/** Draws where the turtle isn't in sight, and marks each pixel of that. */
export const MARKS_HIDDEN = {
  transparent: true, // so that it comes after every block
  stencilWrite: true,
  stencilRef: IN_SIGHT | HIDDEN,
  stencilFunc: NotEqualStencilFunc,
  stencilFuncMask: IN_SIGHT,
  stencilWriteMask: HIDDEN,
  stencilZPass: ReplaceStencilOp,
};

/** Leaves out each pixel where a turtle is in sight, so as not to veil it. */
export const BESIDE_TURTLES = {
  stencilWrite: true, // or it wouldn't look at the marks
  stencilRef: IN_SIGHT,
  stencilFunc: NotEqualStencilFunc,
  stencilFuncMask: IN_SIGHT,
};

/** Draws behind blocks, and around the turtle's marks instead of over them. */
export const AROUND_HIDDEN = {
  transparent: true,
  depthFunc: GreaterDepth,
  depthWrite: false,
  stencilWrite: true, // or it wouldn't look at the marks either
  stencilRef: NOTHING,
  stencilFunc: EqualStencilFunc,
};
