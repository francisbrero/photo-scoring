import { useState } from 'react';
import { ArrowLeft, FolderOpen, Images } from 'lucide-react';
import {
  openEditorSheets,
  prepareEditorSheets,
  sealEditorReply,
  type EditorSheets,
  type MatchedFolder,
} from '../../services/sidecar';

interface Props {
  directory: string | null;
  count: number;
  run: (action: () => Promise<void>) => Promise<void>;
  onReview: () => Promise<void>;
  onFolder: () => Promise<void>;
  onMatch: (match: MatchedFolder) => void;
  onSkip: () => void;
}

export function ReferenceOptions({
  directory, count, run, onReview, onFolder, onMatch, onSkip,
}: Props) {
  const [editing, setEditing] = useState(false);

  if (!editing) {
    return (
      <>
        <p className="text-gray-400 mt-2 leading-5">
          Mark your picks before seeing suggestions, choose a folder of original
          copies or compare with an independent AI edit.
        </p>
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <button className="control primary" disabled={!count} onClick={() => run(onReview)}>
            Blind review
          </button>
          <button className="control" disabled={!count} onClick={() => run(onFolder)}>
            Choose keeper folder
          </button>
          <button className="control" onClick={() => setEditing(true)}>
            <Images size={15} /> AI edit
          </button>
          <button className="text-violet-300 hover:underline px-2 ml-auto" onClick={onSkip}>
            Skip test
          </button>
        </div>
      </>
    );
  }

  return (
    <EditorTest
      key={directory}
      directory={directory}
      count={count}
      run={run}
      onMatch={onMatch}
      onBack={() => setEditing(false)}
    />
  );
}

function EditorTest({
  directory, count, run, onMatch, onBack,
}: Pick<Props, 'directory' | 'count' | 'run' | 'onMatch'> & { onBack: () => void }) {
  const [shuffle, setShuffle] = useState(false);
  const [test, setTest] = useState<EditorSheets | null>(null);
  const [reply, setReply] = useState('');

  async function create() {
    if (!directory) return;
    const destination = await window.electron.dialog.openDirectory('saveEdit');
    if (!destination) return;
    const result = await prepareEditorSheets(directory, count, destination, shuffle);
    setTest(result);
    setReply('');
    window.electron.shell.showItemInFolder(result.brief);
  }

  async function reopen() {
    if (!directory) return;
    const packet = await window.electron.dialog.openDirectory('openEdit');
    if (!packet) return;
    const result = await openEditorSheets(directory, count, packet);
    if ('keeper_folder' in result) {
      onMatch(result);
      return;
    }
    setTest(result);
    setReply('');
  }

  async function save() {
    if (!directory || !test) return;
    onMatch(await sealEditorReply(directory, count, test.packet, reply));
  }

  return (
    <div className="mt-3 space-y-3">
      <div className="flex gap-2 items-center justify-between">
        <h3 className="font-medium">Independent AI edit</h3>
        <button
          className="flex items-center gap-1 text-violet-300 hover:underline"
          onClick={onBack}
        >
          <ArrowLeft size={14} /> Other ways to check
        </button>
      </div>
      {!test ? (
        <>
          <p className="text-gray-300 leading-5">
            Make numbered previews and a brief for a separate assistant. The sheets
            show the photos without filenames, metadata or scores. Photo Scorer
            saves them locally and sends nothing.
          </p>
          {count < 4 ? (
            <p className="text-amber-200">Choose a folder with at least four distinct photos.</p>
          ) : (
            <>
              <label className="flex gap-2 items-center text-gray-300">
                <input
                  type="checkbox"
                  checked={shuffle}
                  onChange={(event) => setShuffle(event.target.checked)}
                />
                Shuffle photo order for a second opinion
              </label>
              <div className="flex flex-wrap gap-2">
                <button className="control primary" onClick={() => run(create)}>
                  <Images size={15} /> Create sheets
                </button>
                <button className="control" onClick={() => run(reopen)}>
                  Open existing test
                </button>
              </div>
            </>
          )}
        </>
      ) : (
        <>
          <div className="flex gap-2 items-center">
            <span className="text-gray-200 truncate mr-auto" title={test.packet}>
              {test.packet.split(/[\\/]/).pop()}
            </span>
            <button
              className="control shrink-0"
              onClick={() => window.electron.shell.showItemInFolder(test.brief)}
            >
              <FolderOpen size={15} /> Show sheets
            </button>
            <button className="text-violet-300 shrink-0 hover:underline" onClick={() => setTest(null)}>
              Change test
            </button>
          </div>
          <p className="text-gray-300 leading-5">
            Give a fresh assistant only the <strong>sheets</strong> folder.
            Ask it to follow BRIEF.md and look at every sheet. Only share photos
            with an editor you trust.
          </p>
          <label className="block">
            Editor’s reply
            <textarea
              className="block w-full mt-1 p-2 rounded-lg text-sm bg-gray-900 border border-gray-600"
              rows={2}
              value={reply}
              spellCheck={false}
              placeholder="Paste the code and photo numbers"
              onChange={(event) => setReply(event.target.value)}
            />
          </label>
          <p className="text-gray-400 text-xs">
            Saving locks this reply and copies the original picks into the test’s
            edit/keepers folder. Your own picks stay separate.
          </p>
          <button
            className="control primary"
            disabled={!reply.trim()}
            onClick={() => run(save)}
          >
            Save and use reply
          </button>
        </>
      )}
    </div>
  );
}
