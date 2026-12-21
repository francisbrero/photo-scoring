import { test } from '@playwright/test';
import { exerciseTravelEditor } from './travelEditor';

if (process.env.PHOTO_SCORE_TEST_SCENE_MODELS === '1') {
  test('rank with Scene coverage and replay after each model removal', async () => {
    await exerciseTravelEditor('apple-scenes');
  });
  if (process.env.PHOTO_SCORE_TEST_FIVE_DIR) {
    test('choose five together and repair one missing scene detail offline', async () => {
      await exerciseTravelEditor('apple-five');
    });
  }
}
