import * as path from 'path';

export function packagedPath() {
  if (process.env.PHOTO_SCORE_TEST_APP) return process.env.PHOTO_SCORE_TEST_APP;
  if (process.platform === 'darwin') {
    return path.resolve('release/mac-arm64/Photo Scorer.app/Contents/MacOS/Photo Scorer');
  }
  if (process.platform === 'win32') return path.resolve('release/win-unpacked/Photo Scorer.exe');
  return path.resolve('release/linux-unpacked/photo-scorer-desktop');
}
