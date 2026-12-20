import { test } from '@playwright/test';
import { exerciseTravelEditor } from './travelEditor';

if (process.env.PHOTO_SCORE_TEST_SCENE_MODELS === '1') {
  test('rank with Scene coverage and replay after each model removal', async () => {
    await exerciseTravelEditor('apple-scenes');
  });
}
