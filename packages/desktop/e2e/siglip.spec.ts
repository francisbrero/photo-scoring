import { test } from '@playwright/test';
import { exerciseTravelEditor } from './travelEditor';

if (process.env.PHOTO_SCORE_TEST_SIGLIP === '1') {
  test('install SigLIP, rank on Apple silicon and replay offline after removal', async () => {
    await exerciseTravelEditor('apple-siglip');
  });
}
