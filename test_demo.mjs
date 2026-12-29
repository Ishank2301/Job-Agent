import assert from "node:assert/strict";
import {compare} from "./demo/score.js";
assert.deepEqual(compare("", "", "", ""),{score:0,found:[],missing:[]});
assert.equal(compare("Python", "Python", "Python", "Python").score,95);
assert.equal(compare("Docker", "", "Docker", "").score,42.9);
assert.deepEqual(compare("SQL SQL Python", "", "SQL", "").missing,["python"]);
