import { useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import { FilterBar } from '../components/FilterBar';
import { PhotoGrid } from '../components/PhotoGrid';
import { Lightbox } from '../components/Lightbox';
import { ExportPanel } from '../components/ExportPanel';
import { usePhotos } from '../hooks/usePhotos';
import { useFilters } from '../hooks/useFilters';
import { useCorrections } from '../hooks/useCorrections';
import { useAuth } from '../contexts/AuthContext';
import type { Photo } from '../types/photo';

export function Dashboard() {
  const { user } = useAuth();
  return user ? <AccountPhotos key={user.id} userId={user.id} /> : null;
}

function AccountPhotos({ userId }: { userId: string }) {
  const { photos, setPhotos, loading, error } = usePhotos();
  const { sortBy, setSortBy, sortedPhotos, stats, mix, setMix, adjustable } = useFilters(photos);
  const {
    corrections,
    updateCorrection,
    exportCorrections,
    exportCSV,
    correctionsCount,
    storageError,
  } = useCorrections(userId, photos);

  const [selectedId, select] = useState('');
  const lightboxIndex = sortedPhotos.findIndex((photo) => photo.id === selectedId);
  const lightboxPhoto = sortedPhotos[lightboxIndex] ?? null;
  const openLightbox = (photo: Photo) => select(photo.id);

  // Handle photo update from Lightbox (e.g., after reprocessing)
  const handlePhotoUpdated = useCallback(
    (updatedPhoto: Photo) => {
      setPhotos((prev) => prev.map((p) => (p.id === updatedPhoto.id ? updatedPhoto : p)));
    },
    [setPhotos],
  );

  const closeLightbox = () => select('');
  function move(delta: number) {
    const next = sortedPhotos[lightboxIndex + delta];
    if (next) select(next.id);
  }

  if (loading) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="text-xl text-[var(--text-muted)]">Loading photos...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="text-xl text-red-400">Error: {error}</div>
      </div>
    );
  }

  if (photos.length === 0) {
    return (
      <div className="flex flex-col justify-center items-center h-64 gap-4">
        <div className="text-xl text-[var(--text-muted)]">No photos yet</div>
        <Link
          to="/upload"
          className="px-6 py-3 bg-[#b6a0ff] text-[#171124] rounded-lg hover:bg-[#c9b9ff] transition-colors"
        >
          Upload Your First Photos
        </Link>
      </div>
    );
  }

  return (
    <>
      <FilterBar
        sortBy={sortBy}
        onSortChange={setSortBy}
        stats={stats}
        mix={mix}
        onMixChange={setMix}
        adjustable={adjustable}
        correctionsCount={correctionsCount}
      >
        <ExportPanel
          correctionsCount={correctionsCount}
          onExportJSON={exportCorrections}
          onExportCSV={exportCSV}
          photos={sortedPhotos}
        />
        <Link
          to="/upload"
          className="flex items-center justify-center rounded-lg bg-[#b6a0ff] px-4 py-2 font-medium text-[#171124] transition-colors hover:bg-[#c9b9ff]"
        >
          Upload More
        </Link>
      </FilterBar>

      {storageError && (
        <p role="alert">Browser storage unavailable. Export your corrections before leaving.</p>
      )}
      <PhotoGrid
        photos={sortedPhotos}
        corrections={corrections}
        onImageClick={openLightbox}
        onCorrectionUpdate={updateCorrection}
      />

      {lightboxPhoto && (
        <Lightbox
          key={lightboxPhoto.id}
          photo={lightboxPhoto}
          onClose={closeLightbox}
          onPrev={() => move(-1)}
          onNext={() => move(1)}
          hasPrev={lightboxIndex > 0}
          hasNext={lightboxIndex < sortedPhotos.length - 1}
          onPhotoUpdated={handlePhotoUpdated}
        />
      )}
    </>
  );
}
