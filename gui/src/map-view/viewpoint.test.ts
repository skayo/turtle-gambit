import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { Vector3 } from "three";
import { type Flight, Viewpoint } from "./viewpoint.ts";

const WINDOW = { width: 1440, height: 900 };
const START = new Vector3(1200, -53, -870);
const STILL: Flight = {
  ahead: 0,
  right: 0,
  up: 0,
  lookRight: 0,
  lookUp: 0,
  closer: 0,
};

let isMotionReduced = false;
let canSee = (_eye: Vector3, _place: Vector3) => true;
Object.assign(globalThis, {
  matchMedia: () => ({ matches: isMotionReduced }),
});
beforeEach(() => {
  isMotionReduced = false;
  canSee = () => true;
});

/** A view of a turtle in the middle of a mine 40 blocks long and wide. */
function viewOfMine() {
  const page = new EventTarget();
  const canvas = Object.assign(new EventTarget(), {
    ownerDocument: page,
    style: {},
    clientWidth: WINDOW.width,
    clientHeight: WINDOW.height,
    getBoundingClientRect: () => ({ left: 0, top: 0, ...WINDOW }),
    setPointerCapture() {},
    releasePointerCapture() {},
  });
  const letGo = { times: 0 };
  const view = new Viewpoint(
    canvas as unknown as HTMLElement,
    () => {},
    () => letGo.times++,
    (eye, place) => canSee(eye, place),
  );
  view.fit(WINDOW, undefined);
  view.startAt(START);
  view.include({ x: START.x - 20, y: START.y - 1, z: START.z - 20 });
  view.include({ x: START.x + 20, y: START.y + 1, z: START.z + 20 });
  view.advance(START, 0);

  const send = (to: EventTarget, type: string, x: number, y: number) => {
    const pointer = { pointerId: 1, pointerType: "mouse", button: 2 };
    const event = Object.assign(new Event(type), pointer);
    to.dispatchEvent(Object.assign(event, { clientX: x, clientY: y }));
  };
  const drag = (x: number, y: number) => {
    send(canvas, "pointerdown", 700, 450);
    send(page, "pointermove", 700 + x, 450 + y);
    send(page, "pointerup", 700 + x, 450 + y);
  };
  const wheel = (deltaY: number, times: number, x = 720, y = 450) => {
    for (let i = 0; i < times; i++) {
      const at = { clientX: x, clientY: y, deltaY };
      canvas.dispatchEvent(Object.assign(new Event("wheel"), at));
    }
  };
  const zoomOut = () => wheel(100, 200);
  const fly = (flight: Partial<Flight>) => {
    view.fly({ ...STILL, ...flight });
    view.advance(START, 100);
  };
  return { view, drag, wheel, zoomOut, fly, letGo };
}

function shownAt(view: Viewpoint, point: Vector3): [x: number, y: number] {
  const { x, y } = view.toScreen(point);
  return [Math.round(x), Math.round(y)];
}

test("the view goes along with the turtle", () => {
  const { view } = viewOfMine();
  const from = view.camera.position.clone().sub(START);
  const turtle = START.clone().add(new Vector3(0, 0, -5));

  view.advance(turtle, 100);

  assert.deepEqual(shownAt(view, turtle), [720, 450]);
  assert.ok(view.camera.position.clone().sub(turtle).distanceTo(from) < 1e-6);
});

test("a view that's dragged away stays put while the turtle works", () => {
  const { view, drag, letGo } = viewOfMine();

  drag(300, 0);
  view.advance(START, 100);
  const { position } = view.camera;
  const stayed = position.clone();
  view.advance(START.clone().add(new Vector3(3, 0, 0)), 200);

  assert.equal(shownAt(view, START)[0] > 900, true);
  assert.ok(position.distanceTo(stayed) < 1e-6);
  assert.equal(letGo.times, 1);
});

test("a view that's flown away stays put while the turtle works", () => {
  const { view, fly, letGo } = viewOfMine();

  fly({ ahead: 0.5 });
  const stayed = view.camera.position.clone();
  view.advance(START.clone().add(new Vector3(3, 0, 0)), 200);

  assert.ok(view.camera.position.distanceTo(stayed) < 1e-6);
  assert.equal(letGo.times, 1);
});

test("flying goes by where the view looks, and never up or down with it", () => {
  const ways: Partial<Flight>[] = [{ ahead: 0.5 }, { right: 0.5 }, { up: 0.1 }];
  for (const way of ways) {
    const { view, fly } = viewOfMine();
    const before = view.camera.position.clone();
    const ahead = view.toward({ x: 720, y: 450 }).setY(0).normalize();
    const up = new Vector3(0, 1, 0);

    fly(way);

    const flown = view.camera.position.clone().sub(before).normalize();
    const right = ahead.clone().cross(up);
    const wanted = way.ahead ? ahead : way.right ? right : up;
    assert.ok(flown.distanceTo(wanted) < 1e-6, JSON.stringify(way));
  }
});

test("looking around and zooming by key keep the turtle in the middle", () => {
  const { view, fly, letGo } = viewOfMine();
  const ahead = () => view.toward({ x: 720, y: 450 });
  const [before, distance] = [ahead(), view.camera.position.distanceTo(START)];

  fly({ lookRight: 1 });
  const right = before
    .clone()
    .setY(0)
    .cross(new Vector3(0, 1, 0));
  assert.ok(ahead().setY(0).distanceTo(right) < 1e-6);
  fly({ lookUp: 0.2 });
  assert.ok(ahead().y > before.y);
  fly({ closer: 0.4 });
  const closer = view.camera.position.distanceTo(START);
  assert.ok(Math.abs(closer - distance / 2) < 1e-6);

  assert.deepEqual(shownAt(view, START), [720, 450]);
  assert.equal(letGo.times, 0);
});

test("the wheel goes toward the turtle, or toward the pointer once let go", () => {
  const { view, drag, wheel } = viewOfMine();
  const corner = { x: 1000, y: 300 };

  wheel(-100, 5, corner.x, corner.y);
  view.advance(START, 100);
  assert.deepEqual(shownAt(view, START), [720, 450]);

  drag(300, 0);
  view.advance(START, 200);
  const eye = view.camera.position.clone();
  const pointedAt = view.toward(corner).multiplyScalar(40).add(eye);
  wheel(-100, 5, corner.x, corner.y);
  view.advance(START, 300);

  assert.ok(view.camera.position.distanceTo(eye) > 1);
  assert.deepEqual(shownAt(view, pointedAt), [corner.x, corner.y]);
});

test("a right click that slips a little doesn't let go of the turtle", () => {
  const { view, drag, letGo } = viewOfMine();

  drag(2, 2);
  view.advance(START, 100);
  const turtle = START.clone().add(new Vector3(3, 0, 0));
  view.advance(turtle, 200);

  assert.equal(letGo.times, 0);
  assert.deepEqual(shownAt(view, turtle), [722, 452]);
});

test("going back brings the turtle to the middle, and up close", () => {
  const { view, drag, zoomOut } = viewOfMine();
  zoomOut();
  drag(300, 200);
  view.advance(START, 100);

  view.goTo(START, 1000);
  assert.equal(view.advance(START, 1250), true);
  assert.equal(view.advance(START, 1500), false);

  assert.deepEqual(shownAt(view, START), [720, 450]);
  assert.ok(view.camera.position.distanceTo(START) < 8);
});

test("a hidden turtle is shown from the nearest side that nothing hides", () => {
  const { view } = viewOfMine();
  const before = view.camera.position.clone().sub(START);
  canSee = (eye, turtle) => eye.x < turtle.x;

  view.goTo(START, 1000);
  view.advance(START, 1250);
  view.advance(START, 1500);

  const after = view.camera.position.clone().sub(START);
  const turned = before.applyAxisAngle(new Vector3(0, 1, 0), -Math.PI / 4);
  assert.deepEqual(shownAt(view, START), [720, 450]);
  assert.ok(after.distanceTo(turned) < 1e-6);
});

test("a turtle that's hidden from all around is shown from where the view was", () => {
  const { view } = viewOfMine();
  const before = view.camera.position.clone();
  canSee = () => false;

  view.goTo(START, 1000);
  view.advance(START, 1500);

  assert.ok(view.camera.position.distanceTo(before) < 1e-6);
});

test("the map opens on the side of the turtle that nothing hides", () => {
  canSee = (eye, turtle) => eye.z < turtle.z;

  const { view } = viewOfMine();

  assert.ok(view.camera.position.z < START.z);
  assert.deepEqual(shownAt(view, START), [720, 450]);
});

test("a view sent to a place stays there while the turtle works", () => {
  const { view, letGo } = viewOfMine();
  const place = START.clone().add(new Vector3(15, 0, 10));

  view.stopAt(place, 1000);
  view.advance(START, 1250);
  view.advance(START.clone().add(new Vector3(3, 0, 0)), 1500);

  assert.deepEqual(shownAt(view, place), [720, 450]);
  assert.equal(view.isFollowing, false);
  assert.equal(letGo.times, 1);
  view.advance(START.clone().add(new Vector3(6, 0, 0)), 2000);
  assert.deepEqual(shownAt(view, place), [720, 450]);

  view.goTo(START, 3000);
  view.advance(START, 3500);
  assert.deepEqual(shownAt(view, START), [720, 450]);
});

test("all of a region comes into view, beside what covers the map", () => {
  const [low, high] = [
    new Vector3(1185, -60, -885),
    new Vector3(1215, -50, -840),
  ];
  const covers = [undefined, { left: 300, top: 0, right: 1440, bottom: 900 }];
  for (const cover of covers) {
    const { view, letGo } = viewOfMine();
    view.fit(WINDOW, cover);
    view.includeWork([low, high]);

    view.showAll(low, high, 0);
    view.advance(START, 10_000);
    view.advance(START.clone().add(new Vector3(9, 0, 0)), 20_000);

    for (const x of [low.x, high.x])
      for (const y of [low.y, high.y])
        for (const z of [low.z, high.z]) {
          const corner = view.toScreen(new Vector3(x, y, z));
          assert.equal(view.isInSight(corner), true, `${x} ${y} ${z}`);
        }
    assert.equal(view.isFollowing, false);
    assert.equal(letGo.times, 1);
  }
});

test("once the work ahead is gone, the view stays at what's been seen", () => {
  const { view, zoomOut } = viewOfMine();
  const farthest = () => {
    view.advance(START, 0);
    zoomOut();
    view.advance(START, 0);
    return view.camera.position.distanceTo(START);
  };
  const before = farthest();
  const farOff = { x: 5000, y: 60, z: 5000 };

  view.includeWork([farOff]);
  assert.ok(farthest() > before * 10);
  view.includeWork([]);
  assert.ok(Math.abs(farthest() - before) < 1e-6);
});

test("following again keeps the distance", () => {
  const { view, drag, zoomOut } = viewOfMine();
  zoomOut();
  drag(300, 200);
  view.advance(START, 100);
  const distance = view.camera.position.distanceTo(START);

  view.follow(START, 1000);
  view.advance(START, 1500);

  assert.deepEqual(shownAt(view, START), [720, 450]);
  assert.ok(view.camera.position.distanceTo(START) > distance / 2);
});

test("the view glides to another turtle, and goes along with that one", () => {
  const { view, letGo } = viewOfMine();
  const other = START.clone().add(new Vector3(15, 0, 10));
  const before = view.camera.position.clone();

  view.follow(other, 1000);
  view.advance(other, 1000);
  assert.ok(view.camera.position.distanceTo(before) < 1e-6);

  view.advance(other, 1500);
  assert.deepEqual(shownAt(view, other), [720, 450]);

  const moved = other.clone().add(new Vector3(0, 0, -5));
  view.advance(moved, 2000);
  assert.deepEqual(shownAt(view, moved), [720, 450]);
  assert.equal(letGo.times, 0);
});

test("following a turtle that's in the middle already changes nothing", () => {
  const { view } = viewOfMine();

  view.follow(START, 1000);

  assert.equal(view.advance(START, 1000), false);
});

test("with reduced motion, going back takes no time", () => {
  isMotionReduced = true;
  const { view, drag } = viewOfMine();
  drag(300, 200);
  view.advance(START, 100);

  view.goTo(START, 1000);

  assert.equal(view.advance(START, 1000), false);
  assert.deepEqual(shownAt(view, START), [720, 450]);
});

test("the view can't be dragged past what's been seen", () => {
  const { view, drag } = viewOfMine();

  for (let i = 0; i < 30; i++) {
    drag(700, 0);
    view.advance(START, 100);
  }

  const center = view.toward({ x: 720, y: 450 });
  const distance = view.camera.position.distanceTo(START);
  const reach = view.camera.position.clone().addScaledVector(center, 9);
  assert.ok(distance < 45, `${distance} blocks away`);
  assert.ok(reach.distanceTo(START) < 35);
});

test("backing away ends where everything fits, from anywhere", () => {
  for (const window of [WINDOW, { width: 390, height: 844 }]) {
    const { view, drag, zoomOut } = viewOfMine();
    view.fit(window, undefined);
    for (let i = 0; i < 30; i++) {
      drag(700, 700);
      view.advance(START, 100);
    }

    zoomOut();
    view.advance(START, 100);

    for (const x of [-20, 20])
      for (const z of [-20, 20]) {
        const corner = START.clone().add(new Vector3(x, 0, z));
        const at = view.toScreen(corner);
        assert.ok(view.isInSight(at), `${x} ${z} is at ${at.x}, ${at.y}`);
      }
    assert.ok(view.camera.position.distanceTo(START) < 250);
  }
});

test("the turtle stays in the middle of what nothing covers", () => {
  const { view } = viewOfMine();

  const beside = { left: 872, top: 237, right: 1380, bottom: 663 };
  view.fit(WINDOW, beside);
  view.advance(START, 100);
  assert.deepEqual(shownAt(view, START), [436, 450]);

  const below = { left: 152, top: 354, right: 660, bottom: 780 };
  view.fit({ width: 720, height: 780 }, below);
  view.advance(START, 100);
  assert.deepEqual(shownAt(view, START), [360, 177]);
});

test("a turtle that's covered, outside, or behind isn't in sight", () => {
  const { view } = viewOfMine();
  view.fit(WINDOW, { left: 872, top: 237, right: 1380, bottom: 663 });

  assert.equal(view.isInSight(new Vector3(436, 450, 0.9)), true);
  assert.equal(view.isInSight(new Vector3(1000, 100, 0.9)), true);
  assert.equal(view.isInSight(new Vector3(1000, 450, 0.9)), false);
  assert.equal(view.isInSight(new Vector3(1500, 450, 0.9)), false);
  assert.equal(view.isInSight(new Vector3(436, 450, 1.1)), false);
});
