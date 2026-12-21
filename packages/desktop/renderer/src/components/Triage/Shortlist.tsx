import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { FolderReview } from './FolderReview';
import { EditorAgreement, TravelAgreement } from './EditorAgreement';
import { CompareEdits } from './CompareEdits';
import { SimilarPicks } from './SimilarPicks';
import { libraryModels, libraryOverlap } from '../../libraryScores';
import { keeperVerdict, percent, previewState } from './target';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  Layers,
  Maximize2,
} from 'lucide-react';
import { downloadText } from '../../../../../shared/review';
import {
  getBaseUrl,
  keeperSummary,
  type LibraryScores,
  type TriageConfig,
  type TriagePhoto,
  type TriageResults,
} from '../../services/sidecar';
import {
  KeeperPosition,
  ReviewImage,
  ReviewPreview,
  type PreviewSelection,
  type RankDifference,
} from './ReviewPreview';
import { SavedRankings } from './SavedRankings';
import { saveForReload, type ReviewDraft } from './session';
import { useReviewExtras } from './useReviewExtras';

interface Props {
  draft?: ReviewDraft;
  mode: TriageConfig['mode'];
  results: TriageResults;
  compareLibrary?: LibraryScores;
  target: string;
  selected: ReadonlySet<string>;
  toggle: (id: string) => void;
  keeperCopy: ReactNode;
  groupSimilar: boolean;
}

function folderResults(all: TriageResults, index: number, ids: Set<string> | null): TriageResults {
  const folder = all.folders?.[index];
  if (!folder || !ids) return all;
  const inside = (p: TriagePhoto) => ids.has(p.image_id);
  const selected = all.selected_photos.filter(inside);
  const skipped = all.unscored_photos.filter(inside);
  return {
    ...all,
    total_input: ids.size,
    final_selected: selected.length,
    pass1_survivors: ids.size - skipped.length,
    selected_photos: selected,
    unscored_photos: skipped,
    remaining_photos: all.remaining_photos.filter(inside),
    missed_keepers: all.missed_keepers.filter(inside),
    keeper_report: folder.keeper_report,
    saved_rankings: folder.saved_rankings,
    saved_keeper_ranks: folder.saved_keeper_ranks,
    combined_at_30: folder.combined_at_30,
  };
}

export function Shortlist({
  draft,
  mode,
  results: all,
  compareLibrary,
  target,
  selected,
  toggle,
  keeperCopy,
  groupSimilar,
}: Props) {
  const [folder, setFolder] = useState(
    draft?.folder !== undefined && all.folders?.[draft.folder] ? draft.folder : 0,
  );
  const scope = all.folders?.[folder];
  const ids = useMemo(() => (scope ? new Set(scope.image_ids) : null), [scope]);
  const results = useMemo(() => folderResults(all, folder, ids), [all, folder, ids]);
  const canComparePicks = mode === 'apple' || mode === 'apple-scenes' || mode === 'apple-five';
  const [showRanks, setShowRanks] = useState(false);
  const overlap = useMemo(
    () => libraryOverlap(compareLibrary, results, !!scope),
    [compareLibrary, results, scope],
  );
  const {
    alternatives,
    missed_keepers: missed,
    unscored_photos: skipped,
    keeper_report: report,
  } = results;
  const [base, setBase] = useState('');
  const [saving, setSaving] = useState(false);
  const [summaryError, setSummaryError] = useState('');
  const [expanded, setExpanded] = useState(draft?.expanded ?? '');
  const { seenAll, moreAll, setMore, countExtras, counting, countError } = useReviewExtras(
    all,
    draft,
  );
  const seen = ids ? new Set([...seenAll].filter((id) => ids.has(id))) : seenAll;
  const more = useMemo(
    () => (ids ? moreAll.filter((p) => ids.has(p.image_id)) : moreAll),
    [moreAll, ids],
  );
  const [batchStart, setBatchStart] = useState(-1);
  const nextCard = useRef<HTMLButtonElement | null>(null);
  const [failed, setFailed] = useState(new Set<number>());
  const previewError = failed.has(folder);
  const verified = useRef(new Set<string>());
  const [loaded, setLoaded] = useState(new Set<number>());
  const allLoaded = loaded.has(folder);
  const [detail, setDetail] = useState<PreviewSelection | null>(null);
  const extraPanel = useRef<HTMLElement>(null);
  const reviewCount = results.final_selected + seen.size;
  const budget = Math.floor((results.total_input * 3) / 10);
  // Stop at the budget before offering an explicitly over-budget batch.
  const step = Math.max(1, Math.floor(results.total_input / 10));
  const next = results.remaining_photos
    .filter((p) => !seen.has(p.image_id))
    .slice(0, reviewCount < budget ? Math.min(step, budget - reviewCount) : step);
  const after = reviewCount + next.length;
  const unanimous = missed.filter((photo) => report?.other_edits?.unanimous_ids.includes(photo.image_id));
  const additional = unanimous.filter((photo) => !seen.has(photo.image_id)).length;
  const extra =
    expanded === 'missed'
      ? missed
      : expanded === 'unanimous'
        ? unanimous
        : expanded === 'skipped'
          ? skipped
          : (alternatives[expanded] ?? []);
  const winner = results.selected_photos.find((p) => p.image_id === expanded);
  const comparison = winner ? [winner, ...extra] : extra;
  const previews = previewState(results.final_selected, allLoaded, previewError);
  const verdict = report && keeperVerdict(report, reviewCount, previews, results.exploratory);

  async function saveSummary() {
    setSaving(true);
    setSummaryError('');
    try {
      const text = await keeperSummary(all, seenAll, loaded, failed);
      downloadText(text, 'keeper-test.txt');
    } catch (reason) {
      setSummaryError(
        reason instanceof Error ? reason.message : 'Could not save the test summary.',
      );
    } finally {
      setSaving(false);
    }
  }

  const actions = all.primary_ranking && (
    <div className="flex items-center flex-wrap gap-3 text-sm">
      {keeperCopy}
      <button
        type="button"
        className="inline-flex items-center gap-1 text-violet-300 hover:underline"
        title="Save the initial result and review cost for the whole test, without paths or photo IDs"
        disabled={saving || counting}
        onClick={saveSummary}
      >
        <Download size={14} /> Save test summary
      </button>
      {summaryError && (
        <p role="alert" className="text-amber-200">
          {summaryError}
        </p>
      )}
    </div>
  );

  function verifyPreview(id: string, ready: boolean) {
    if (!ready) {
      setFailed((current) => new Set(current).add(folder));
      return;
    }
    if ((!report && !scope) || allLoaded) return;
    verified.current.add(id);
    if (results.selected_photos.every((p) => verified.current.has(p.image_id))) {
      setLoaded((current) => new Set(current).add(folder));
    }
  }

  function switchFolder(index: number) {
    if (counting || index === folder) return;
    setFolder(index);
    setExpanded('');
    setDetail(null);
    setBatchStart(-1);
  }

  useEffect(() => {
    const save = () =>
      saveForReload({
        jobId: results.job_id,
        checked: [...selected],
        folder,
        seen: [...seenAll],
        more: moreAll.map((p) => p.image_id),
        expanded,
      });
    window.addEventListener('pagehide', save);
    return () => window.removeEventListener('pagehide', save);
  }, [results.job_id, selected, seenAll, moreAll, expanded, folder]);

  useEffect(() => {
    const refresh = () => {
      verified.current.clear();
      setFailed(new Set());
      setLoaded(new Set());
      void getBaseUrl()
        .then(setBase)
        .catch(() => setFailed(new Set(all.folders?.length ? all.folders.map((_, i) => i) : [0])));
    };
    refresh();
    return window.electron.sidecar.onRestart(refresh);
  }, [all.folders]);

  useEffect(() => {
    if (expanded) extraPanel.current?.focus();
  }, [expanded]);

  useEffect(() => {
    if (more.length) {
      nextCard.current?.focus({ preventScroll: true });
      nextCard.current?.scrollIntoView({ block: 'center' });
    }
  }, [more]);

  async function countIfNew(photo: TriagePhoto) {
    if (results.selected_photos.some((p) => p.image_id === photo.image_id)) return true;
    return countExtras([photo]);
  }

  async function inspectLibrary() {
    if (!overlap?.omitted.length || !(await countIfNew(overlap.omitted[0]))) return;
    setDetail({ photos: overlap.omitted, initial: 0, library: overlap });
  }

  async function inspectDifference(ids: string[], difference: RankDifference) {
    // Keep an unchecked or previously missed original available for copying.
    // Charge only the keeper currently opened, never the whole difference.
    const byId = new Map([...results.selected_photos, ...missed].map((p) => [p.image_id, p]));
    const photos = ids.flatMap((id) => byId.get(id) ?? []);
    if (!photos.length || !(await countIfNew(photos[0]))) return;
    setDetail({ photos, initial: 0, difference });
  }

  function changedKeepers(label: string, ranks: Record<string, number>) {
    const ids = Object.keys(ranks);
    if (!ids.length) return null;
    return (
      <button
        className="text-violet-300 hover:underline"
        onClick={() => inspectDifference(ids, 'grouping')}
      >
        {label} {ids.length} {ids.length === 1 ? 'keeper' : 'keepers'}
      </button>
    );
  }

  async function reveal(id: string, photos: TriagePhoto[]) {
    if (!(await countExtras(photos))) return;
    setExpanded((previous) => (previous === id ? '' : id));
  }

  async function showNext() {
    if (!(await countExtras(next))) return;
    setBatchStart(more.length);
    setExpanded('');
    setMore([...moreAll, ...next]);
  }

  function card(photo: TriagePhoto, index: number, photos: TriagePhoto[]) {
    const initial = photos === results.selected_photos;
    const libraryRank = showRanks && overlap?.ranks.get(photo.image_id);
    const checked = selected.has(photo.image_id);
    const siblings = initial && alternatives[photo.image_id];
    return (
      <div key={photo.image_id} className="group relative min-w-0">
        <button
          ref={photos === more && index === batchStart ? nextCard : undefined}
          className={`relative overflow-hidden w-full rounded-lg border-2 ${checked ? 'border-violet-300' : 'border-transparent hover:border-gray-400'}`}
          aria-pressed={checked}
          aria-label={photo.filename}
          aria-description={
            libraryRank && overlap
              ? `Library rank ${libraryRank}, score ${overlap.scores[photo.image_id].toFixed(1)}`
              : undefined
          }
          onClick={() => toggle(photo.image_id)}
        >
          <div className="relative">
            <ReviewImage
              key={base}
              base={base}
              photo={photo}
              onPreview={initial ? (ready) => verifyPreview(photo.image_id, ready) : undefined}
            />
            {report && (
              <span className="absolute left-2 bottom-2">
                <KeeperPosition report={report} photo={photo} />
              </span>
            )}
          </div>
          {checked && (
            <Check
              size={21}
              className="p-1 bg-violet-300 rounded-full text-gray-950 absolute right-2 top-2"
            />
          )}
          <div className="p-2 bg-gray-900 flex items-center justify-between gap-2">
            <span className="truncate text-xs">{photo.filename}</span>
            {'rating' in photo && photo.rating != null && (
              <data value={photo.rating} className="text-violet-300 font-semibold tabular-nums">
                {photo.rating.toFixed(1)}
              </data>
            )}
          </div>
          {libraryRank && overlap && (
            <div className="bg-gray-900 px-2 pb-2 flex justify-between text-xs tabular-nums text-gray-300">
              <span>Library #{libraryRank}</span>
              <span>{overlap.scores[photo.image_id].toFixed(1)}</span>
            </div>
          )}
        </button>
        <div className="absolute left-2 top-2 flex gap-1">
          <button
            className="tool bg-gray-900/90 opacity-80 group-hover:opacity-100"
            title={`Inspect ${photo.filename}`}
            onClick={() => setDetail({ photos, initial: index })}
          >
            <Maximize2 size={15} />
          </button>
          <button
            className="tool bg-gray-900/90 opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            title="Reveal in Finder"
            onClick={() => window.electron.shell.showItemInFolder(photo.file_path)}
          >
            <ExternalLink size={15} />
          </button>
        </div>
        {siblings && (
          <button
            className="mt-1 inline-flex items-center gap-1 text-xs text-violet-300 hover:underline"
            aria-expanded={expanded === photo.image_id}
            onClick={() => reveal(photo.image_id, siblings)}
          >
            <Layers size={14} /> {siblings.length} similar{' '}
            {siblings.length === 1 ? 'frame' : 'frames'}
          </button>
        )}
      </div>
    );
  }

  return (
    <>
      <FolderReview
        results={all}
        current={folder}
        open={switchFolder}
        seen={seenAll}
        loaded={loaded}
        failed={failed}
        actions={actions}
      />
      {canComparePicks && results.selected_photos.length > 1 && (
        <SimilarPicks
          key={`${all.job_id}/${folder}`}
          jobId={all.job_id}
          folder={scope ? folder : undefined}
          picks={results.selected_photos}
          base={base}
          selected={selected}
          toggle={toggle}
          inspect={setDetail}
        />
      )}
      {overlap && compareLibrary && (
        <section
          aria-label="Library comparison"
          className="mb-4 rounded-lg border border-gray-700 bg-gray-900/50 px-3 py-2 text-sm text-gray-300"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span>
              {overlap.shared} of {overlap.count} also in the top {overlap.count} by library score
              {scope && ' in this folder'}
            </span>
            <button
              type="button"
              className="text-violet-300 hover:underline"
              aria-expanded={showRanks}
              onClick={() => setShowRanks(!showRanks)}
            >
              {showRanks ? 'Hide library ranks' : 'Show library ranks'}
            </button>
          </div>
          {showRanks && (
            <>
              <p className="mt-1 text-xs text-gray-400">
                {libraryModels[compareLibrary.backend]} · {compareLibrary.weight}% aesthetic and{' '}
                {100 - compareLibrary.weight}% technical. Choose Library scores with grouping off to
                match this order.
              </p>
              {overlap.omitted.length > 0 && (
                <div className="flex items-center flex-wrap gap-x-4 gap-y-1 mt-2">
                  <button
                    type="button"
                    className="text-violet-300 hover:underline"
                    disabled={counting}
                    onClick={inspectLibrary}
                  >
                    Inspect {overlap.omitted.length} top{' '}
                    {overlap.omitted.length === 1 ? 'photo' : 'photos'} outside the shortlist
                  </button>
                  <span className="text-xs text-gray-400">
                    One at a time · {reviewCount} of {results.total_input} shown
                    {reviewCount >= budget && overlap.omitted.some((p) => !seen.has(p.image_id)) && (
                      <span className="text-amber-200"> · New views exceed the 30% budget</span>
                    )}
                  </span>
                </div>
              )}
            </>
          )}
        </section>
      )}
      {countError && !detail && (
        <p role="alert" className="mb-3 text-amber-200">
          {countError}
        </p>
      )}
      {previewError && (
        <p role="alert" className="text-amber-200 mb-3">
          Some previews failed. Verify the originals and rerun triage before relying on this list.
        </p>
      )}
      {detail && (
        <ReviewPreview
          {...detail}
          reviewCount={reviewCount}
          onInspect={countIfNew}
          countError={countError}
          report={report}
          keeperRanks={results.saved_keeper_ranks}
          base={base}
          selected={selected}
          toggle={toggle}
          close={() => setDetail(null)}
        />
      )}
      {results.comparison_notes?.map((message) => (
        <p key={message} className="mb-3 text-sm text-amber-200">
          {message}
        </p>
      ))}
      {report && (
        <section
          aria-label="Keeper test"
          className="rounded-xl border border-gray-700 bg-gray-900 mb-5 p-4"
        >
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-xs text-gray-400 mb-1">
                Initial shortlist · Goal of at least {report.needed_hits}{' '}
                {report.needed_hits === 1 ? 'keeper' : 'keepers'} in at most {report.budget}{' '}
                {report.budget === 1 ? 'photo' : 'photos'}
              </p>
              <h3 className="text-lg font-semibold">
                {report.hits} of {report.keeper_count}{' '}
                {report.keeper_count === 1 ? 'keeper' : 'keepers'} found · {percent(report.recall)}
              </h3>
            </div>
            <span className={verdict === 'Target met' ? 'text-emerald-300' : 'text-amber-200'}>
              {verdict}
            </span>
          </div>
          {results.exploratory && (
            <p className="mt-2 text-sm text-amber-200">
              {results.test_issue === 'ranking'
                ? 'The first test used a different ranking, grouping or budget, or the rankings were compared first. Check this setup on a new collection.'
                : 'The first picks differed, or some photos were ranked before you chose. For an independent test, make your picks before viewing suggestions in any folder.'}
            </p>
          )}
          <div className="flex items-center flex-wrap gap-x-5 gap-y-2 text-sm text-gray-300 mt-2">
            <span>{percent(report.review_fraction)} to review</span>
            {report.same_size_hits != null && (!report.strongest || report.strongest.count === report.keeper_count) && (
              <span title="Exact matches if the app chose as many photos as the editor did">
                Top {report.keeper_count} overlap · {report.same_size_hits}/{report.keeper_count}
              </span>
            )}
            <span>
              {report.precision == null
                ? scope?.target === 0
                  ? 'No review slots'
                  : 'No photos could be scored'
                : `${percent(report.precision)} of picks were keepers`}
            </span>
            <span>
              {report.min_review_for_90 == null
                ? 'Some keepers could not be scored'
                : `${report.min_review_for_90} ${report.min_review_for_90 === 1 ? 'photo' : 'photos'} needed for 90% recall`}
            </span>
            {missed.length > 0 && (
              <button
                className="inline-flex items-center gap-1 text-violet-300 hover:underline"
                onClick={() => reveal('missed', missed)}
                aria-expanded={expanded === 'missed'}
              >
                {expanded === 'missed' ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                {expanded === 'missed' ? 'Hide' : 'See'} {missed.length} missed{' '}
                {missed.length === 1 ? 'keeper' : 'keepers'}
              </button>
            )}
            {!scope && actions}
          </div>
          <div className="flex items-center flex-wrap gap-x-5">
            <EditorAgreement reports={[report]} />
            <CompareEdits
              key={folder}
              folder={scope?.name}
              results={results}
              report={report}
              base={base}
              seen={seen}
              countExtras={countExtras}
              counting={counting}
              countError={countError}
              inspect={setDetail}
            />
          </div>
          {report.other_edits && (
            <div className="flex items-center flex-wrap gap-x-5">
              <TravelAgreement reports={[report]} />
              {unanimous.length > 0 && (
                <button
                  type="button"
                  className="text-sm text-violet-300 hover:underline mt-2"
                  disabled={counting}
                  aria-expanded={expanded === 'unanimous'}
                  onClick={() => reveal('unanimous', unanimous)}
                >
                  {expanded === 'unanimous' ? 'Hide' : 'Show'} {unanimous.length} missed unanimous{' '}
                  {unanimous.length === 1 ? 'pick' : 'picks'}
                  {additional > 0 && (
                    <> · +{additional} {additional === 1 ? 'review' : 'reviews'}
                      {reviewCount + additional > budget && ' (over budget)'}
                    </>
                  )}
                </button>
              )}
            </div>
          )}
          {report.grouping && (
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-gray-300">
              <span>
                {report.grouping.replaced
                  ? `Burst grouping replaced ${report.grouping.replaced} of ${report.reviewed} photos.`
                  : 'Burst grouping kept the same shortlist.'}
                {report.grouping.replaced > 0 &&
                  !Object.keys(report.grouping.gained).length &&
                  !Object.keys(report.grouping.lost).length &&
                  ' The same keepers made the cut.'}
              </span>
              {changedKeepers('Gained', report.grouping.gained)}
              {changedKeepers('Lost', report.grouping.lost)}
            </div>
          )}
          <SavedRankings
            key={folder}
            target={target}
            primary={results.primary_ranking}
            previews={previews}
            inspect={inspectDifference}
            reviewCount={reviewCount}
            rows={results.saved_rankings}
            keeperRanks={results.saved_keeper_ranks}
            combined={results.combined_at_30}
            report={report}
            total={results.total_input}
            groupSimilar={groupSimilar}
            testIssue={results.test_issue}
          />
        </section>
      )}
      {!results.final_selected && !report && (
        <p role="alert" className="mb-2 text-amber-200">
          {scope?.target === 0
            ? 'The chosen percentage rounds down to zero photos in this folder.'
            : 'No photos could be scored. Check the original files or try another mode.'}
        </p>
      )}
      {skipped.length > 0 && (
        <button
          className="mb-3 inline-flex items-center gap-1 text-sm text-amber-200 hover:underline"
          onClick={() => reveal('skipped', skipped)}
          aria-expanded={expanded === 'skipped'}
        >
          {expanded === 'skipped' ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          {expanded === 'skipped' ? 'Hide' : 'Inspect'} {skipped.length} skipped{' '}
          {skipped.length === 1 ? 'photo' : 'photos'}
        </button>
      )}
      {seen.size > 0 && (
        <p role="status" className="mb-3 text-xs text-gray-300">
          Including extra frames opened · {reviewCount} of {results.total_input} (
          {percent(reviewCount / results.total_input)}) shown
          {reviewCount * 10 > results.total_input * 3 && ' · Over 30% budget'}
          {all.reviewed_extras?.some((key) => seen.has(key)) &&
            ' · Includes earlier reviews of this test'}
        </p>
      )}
      {expanded && (
        <section
          ref={extraPanel}
          tabIndex={-1}
          aria-label="Extra photos"
          className="mb-4 rounded-xl border border-gray-700 p-3 bg-gray-900"
        >
          <div className="flex items-center justify-between mb-3">
            <h3 className="font-medium">
              {winner
                ? 'Compare similar frames'
                : expanded === 'skipped'
                  ? 'Skipped photos'
                  : expanded === 'unanimous'
                    ? 'Missed unanimous picks'
                    : 'Missed keepers'}
            </h3>
            <button className="control" onClick={() => setExpanded('')}>
              Close comparison
            </button>
          </div>
          {expanded === 'skipped' && (
            <p className="mb-3 text-xs text-gray-300">
              These photos could not be scored. Check the originals before deciding what to keep.
            </p>
          )}
          {(expanded === 'missed' || expanded === 'unanimous') && (
            <p className="mb-3 text-xs text-gray-300">
              {results.final_selected
                ? `The shortlist ended at rank ${results.final_selected}. Closest misses appear first, followed by any unscored photos.`
                : scope?.target === 0
                  ? 'This folder had no review slots.'
                  : 'No photos could be scored. Check the original files.'}
            </p>
          )}
          <div className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(210px,1fr))]">
            {comparison.map(card)}
          </div>
        </section>
      )}
      <div
        className={`grid gap-3 grid-cols-[repeat(auto-fit,minmax(178px,1fr))] ${results.final_selected === 1 ? 'max-w-[460px] mx-auto' : ''}`}
      >
        {results.selected_photos.map(card)}
      </div>
      {more.length > 0 && (
        <section aria-label="Beyond the shortlist" className="mt-5 border-t border-gray-700 pt-4">
          <h3 className="font-medium">Beyond the shortlist</h3>
          <p className="mb-3 text-xs text-gray-300 mt-1">
            {reviewCount} of {results.total_input} shown ·{' '}
            {percent(reviewCount / results.total_input)}
            {reviewCount > budget && ' · Over 30% budget'}
            {report && ' · The original test result stays fixed.'}
          </p>
          <div className="grid gap-3 grid-cols-[repeat(auto-fit,minmax(178px,1fr))]">
            {more.map(card)}
          </div>
        </section>
      )}
      {next.length > 0 && (
        <div className="flex items-center justify-between flex-wrap gap-3 mt-4 border-t border-gray-700 pt-4">
          <p className="text-xs text-gray-300">
            Same ranking · Extends review to {after} of {results.total_input} (
            {percent(after / results.total_input)})
            {after > budget && (
              <span className="text-amber-200"> · Would exceed the 30% budget</span>
            )}
          </p>
          <button type="button" className="control" disabled={counting} onClick={showNext}>
            Review {next.length} more {next.length === 1 ? 'photo' : 'photos'}
          </button>
        </div>
      )}
    </>
  );
}
