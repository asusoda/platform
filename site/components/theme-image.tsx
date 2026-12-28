// An image with one file for light mode and one for dark mode. CSS shows the right one, so the page needs no script and
// never flashes the wrong one. When both are the same file, it is one image.
import Image, { type ImageProps } from 'next/image';

interface ThemeImageProps extends Omit<ImageProps, 'src'> {
  light: string;
  dark: string;
}

export function ThemeImage({ light, dark, alt, className = '', ...size }: ThemeImageProps) {
  if (light === dark) return <Image src={light} alt={alt} className={className} {...size} />;
  return (
    <>
      <Image src={light} alt={alt} className={`${className} dark:hidden`} {...size} />
      <Image src={dark} alt={alt} className={`${className} hidden dark:block`} {...size} />
    </>
  );
}
