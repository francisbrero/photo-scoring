import { test } from '@playwright/test';
import { exerciseTravelEditor } from './travelEditor';

if (process.env.PHOTO_SCORE_TEST_QWEN_VISION === '1') {
  test('rank with SigLIP and Qwen Vision, restart and replay after each removal', async () => {
    await exerciseTravelEditor('apple-siglip-qwen');
  });
}
