import type { Photo } from './scoring';

function sample(
  n: number,
  name: string,
  height: number,
  values: number[],
  critique: string,
  tip: string,
): Photo {
  const [composition, subject_strength, visual_appeal, sharpness, exposure_balance, noise_level] =
    values.map((v) => v / 100);
  const src = '/samples/' + n + '.webp';
  return {
    id: String(n),
    name: name + '.webp',
    width: 1500,
    height,
    src,
    thumb: src,
    sample: true,
    favorite: false,
    source: 'Sample review',
    critique,
    tip,
    attributes: {
      composition,
      subject_strength,
      visual_appeal,
      sharpness,
      exposure_balance,
      noise_level,
    },
  };
}

export const samples = [
  sample(
    1,
    'Alpine Glow',
    1000,
    [96, 90, 98, 93, 94, 88],
    'Warm light on the peaks draws the eye across the frame. The cool blanket of clouds gives the ridgeline depth and a strong sense of scale.',
    'Lift the shadows slightly on the right ridge to reveal more detail without losing the silhouette.',
  ),
  sample(
    2,
    'Emerald Lake',
    1000,
    [93, 95, 89, 92, 86, 92],
    'The small boat gives the lake a sense of scale. Its warm wood stands out against the turquoise water.',
    'Recover highlights in the sky to separate the distant peaks.',
  ),
  sample(
    3,
    'Highland Mist',
    894,
    [92, 86, 94, 88, 84, 89],
    'The narrow path carries the eye through layers of mist toward the light breaking over the hills.',
    'Try a subtle local contrast adjustment on the nearest ridge.',
  ),
  sample(
    4,
    'Open Road',
    2250,
    [95, 88, 85, 87, 84, 86],
    'The yellow lines lead straight into the bend. The quiet sky balances the detail in the rocks.',
    'Crop a little sky to bring the vanishing point closer to the upper third.',
  ),
  sample(
    5,
    'After Dark',
    1001,
    [86, 92, 96, 81, 82, 74],
    'The bright arc of stars repeats the angle of the ridge. The dark foreground keeps attention on the sky.',
    'Reduce color noise selectively in the darker blue tones.',
  ),
  sample(
    6,
    'Through the Pines',
    999,
    [88, 75, 89, 86, 81, 91],
    'Tall trunks frame a pool of warm light. The path provides a route through an otherwise busy scene.',
    'Darken the brightest leaves at the edges to draw attention inward.',
  ),
  sample(
    7,
    'Quiet Layers',
    2250,
    [90, 73, 91, 74, 87, 87],
    'Each successive ridge fades into a softer tone, giving the image a gentle rhythm.',
    'Try trimming the brightest strip of sky to emphasize the layers.',
  ),
  sample(
    8,
    'Crossing',
    1000,
    [79, 87, 77, 85, 76, 86],
    'The bow anchors the foreground and points toward the far shore. Bright cliffs compete for attention.',
    'Bring down the whites in the upper half to recover more rock texture.',
  ),
  sample(
    9,
    'Valley Floor',
    1000,
    [81, 75, 84, 84, 70, 78],
    'The silhouette of the pine echoes the steep wall beyond it. Deep shade obscures some foreground detail.',
    'Lift the darkest tones around the tree while protecting the backlight.',
  ),
  sample(
    10,
    'Still Water',
    1000,
    [79, 66, 80, 74, 78, 83],
    'Thin clouds mirror the horizontal shoreline. The wide view leaves several possible focal points.',
    'Test a panoramic crop that keeps the snow line and reflection together.',
  ),
];
