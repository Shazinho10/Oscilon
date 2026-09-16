/* The Oscilon mark. Used in three places at three sizes, so it lives here once.
   `className` and `gradientId` come in as PROPS — notes passed down from the parent. */

interface LogoProps {
  className?: string;
  gradientId?: string;
  flat?: string; // pass a plain colour instead of the gradient
}

export default function Logo({ className, gradientId = 'logo', flat }: LogoProps) {
  return (
    <svg className={className} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      {!flat && (
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#FF7759" />
            <stop offset=".55" stopColor="#FFB7A3" />
            <stop offset="1" stopColor="#B9A6F3" />
          </linearGradient>
        </defs>
      )}
      <rect width="32" height="32" rx="9" fill="#1B1B1A" />
      <path
        d="M5 16c2.2-6.2 4-6.2 6 0s3.8 6.2 6 0 3.8-6.2 6 0"
        stroke={flat ?? `url(#${gradientId})`}
        strokeWidth="2.3"
        strokeLinecap="round"
        fill="none"
      />
    </svg>
  );
}
