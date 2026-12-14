import { maskPath } from "../../lib/identicon";
import type { Kind } from "./metrics";

// One square per cell. The silhouettes and face details share an integer grid.
const characters = {
  builder: [
    ".....xxx.....",
    "...xxxoxxx...",
    "..xxxxoxxxx..",
    "..xxxxoxxxx..",
    ".xxxxxxxxxxx.",
    "xxxxxxxxxxxxx",
    "..xxxxxxxxx..",
    ".xxooxxxooxx.",
    ".xxooxxxooxx.",
    "..xxxxxxxxx..",
    "..xxxoooxxx..",
    "...xxxxxxx...",
    "....xx.xx....",
  ],
  connector: [
    ".xx.......xx.",
    ".xx.......xx.",
    "..xx.....xx..",
    "...xxxxxxx...",
    "..xxxxxxxxx..",
    ".xxooxxxooxx.",
    "xxxooxxxooxxx",
    "oxxxxxxxxxxxo",
    "oxxxoxxxoxxxo",
    ".xxxxoooxxxx.",
    "..xxxxxxxxx..",
    ".xx..xxx..xx.",
    "xx.........xx",
  ],
  keeper: [
    "......x......",
    "....xxxxx....",
    ".xxxxxxxxxxx.",
    "xxxxxxxxxxxxx",
    "xxooooxooooxx",
    "xxoxxoooxxoxx",
    "xxoxxoooxxoxx",
    ".xxoooxoooxx.",
    ".xxxxxxxxxxx.",
    "..xxxoooxxx..",
    "...xxxxxxx...",
    ".....xxx.....",
    "......x......",
  ],
  explorer: [
    ".........x...",
    "........xxx..",
    "....xxx..x...",
    "..xxxxxxxxx..",
    ".xxxxxxxxxxx.",
    ".xooooooooox.",
    "xxoxxoooxxoxx",
    "xxoxxoooxxoxx",
    "xxoooooooooxx",
    ".xxxxxxxxxxx.",
    "..xxxxoxxxx..",
    "...xxxxxxx...",
    ".....xxx.....",
  ],
  specialist: [
    "xx.........xx",
    "xxx..xxx..xxx",
    ".xxxxxxxxxxx.",
    ".xxoooooooxx.",
    ".xoooxxxooox.",
    "xxooxxooxxoxx",
    "xxooxxooxxoxx",
    "xxoooxxxxooxx",
    ".xxoooooooxx.",
    "..xxxxxxxxx..",
    "...xxoooxx...",
    "..xxxxxxxxx..",
    ".xxx.....xxx.",
  ],
  "new-wave": [
    ".......xxx...",
    ".....xxxxxx..",
    "....xxx...xx.",
    "...xxx.......",
    "..xxxxxxx....",
    "..xxxxxxxxx..",
    ".xxooxxxooxx.",
    ".xxooxxxooxx.",
    ".xxxxxxxxxxxx",
    "xxxxoxxxoxxxx",
    "xxxxxoooxxxx.",
    "..xxxxxxxxx..",
    "xxxx...xxxxxx",
  ],
} satisfies Record<Kind, string[]>;

export const inks: Record<Kind, [string, string, string]> = {
  builder: ["#c3fb62", "#ffbd40", "#ff7345"],
  connector: ["#fd72c3", "#a568ff", "#8459ff"],
  keeper: ["#9ebaff", "#a568ff", "#8459ff"],
  explorer: ["#ffbd40", "#ff7345", "#fd72c3"],
  specialist: ["#69e9d8", "#9ebaff", "#8459ff"],
  "new-wave": ["#ff7345", "#fd72c3", "#c5a5ff"],
};

export function layers(kind: Kind) {
  const pattern = characters[kind];
  const body = maskPath(pattern.map((row) => row.replaceAll(/[xo]/g, "1")));
  const face = maskPath(pattern.map((row) => row.replaceAll("o", "1")));
  const [ink, mid, far] = inks[kind];
  return [
    { d: body, fill: far, x: 3, y: 0 },
    { d: body, fill: mid, x: 2, y: 1 },
    { d: body, fill: ink, x: 1, y: 2 },
    { d: face, fill: "#0d1010", x: 1, y: 2 },
  ];
}
