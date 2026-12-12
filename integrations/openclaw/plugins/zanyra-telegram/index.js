// OpenClaw loads this file (see package.json "openclaw.extensions").
// Everything lives in bridge.js so the tests can give it a fake backend.
import { createZanyraPlugin } from "./bridge.js";

export default createZanyraPlugin();
