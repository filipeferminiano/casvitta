'use client';

import { MapPins, type MapPin } from '@casvitta/ui';
import Link from 'next/link';

/** Results map (VG4): approximate points per stay, never the address. */
export function StayMap({
  label,
  caption,
  pins,
}: {
  label: string;
  caption: string;
  pins: MapPin[];
}) {
  return (
    <MapPins
      label={label}
      caption={caption}
      pins={pins}
      renderLink={(href, className, children) => (
        <Link href={href} className={className}>
          {children}
        </Link>
      )}
      className="sticky top-4 aspect-[3/4]"
    />
  );
}
