import Image from 'next/image';

// A docs image from site/public with a dark-mode file. For an image with no -dark file, light and dark are the same.
export function ThemeImage({ alt, light, dark }: { alt: string; light: string; dark: string }) {
  const props = { alt, width: 640, height: 300, className: 'h-auto w-full rounded-lg border' };
  if (light === dark) return <Image src={light} {...props} />;
  return (
    <>
      <Image src={light} {...props} className={`${props.className} dark:hidden`} />
      <Image src={dark} {...props} className={`${props.className} hidden dark:block`} />
    </>
  );
}
