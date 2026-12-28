// Paths on a pod, and saving a file of a pod to the officer's computer.
export const HOME = '/workspace';

export const joinPath = (folder: string, name: string) => (folder === '/' ? `/${name}` : `${folder}/${name}`);
export const parentPath = (folder: string) => folder.slice(0, folder.lastIndexOf('/')) || '/';
export const fileName = (path: string) => path.split('/').pop() || 'file';

// How long the temporary link of a download stays, so the browser has started the download before it goes.
const LINK_LIFETIME_MS = 1000;

// a bit of a trick. we cant use a normal link, because the request needs our token in a header. so fetch it
// ourselves, make a link to the thing in memory, click it, and throw it away.
// Saves a blob as a file through a temporary link.
export function saveBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), LINK_LIFETIME_MS);
}
