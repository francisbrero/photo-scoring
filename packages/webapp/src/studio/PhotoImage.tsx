import { useCallback, type ComponentPropsWithoutRef } from 'react';

type Props = Omit<ComponentPropsWithoutRef<'img'>, 'src'> & { src: string | Blob };

// IndexedDB can return file-backed blobs without reading all preview bytes into
// JS memory. Only mounted images need object URLs. Samples and CSVs have URLs.
export function PhotoImage({ src, ...props }: Props) {
  const attach = useCallback(
    (img: HTMLImageElement | null) => {
      if (!img || typeof src === 'string') return;
      const url = URL.createObjectURL(src);
      img.src = url;
      return () => URL.revokeObjectURL(url);
    },
    [src],
  );

  return <img {...props} ref={attach} src={typeof src === 'string' ? src : undefined} />;
}
