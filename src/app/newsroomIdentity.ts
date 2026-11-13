export function newsroomWebsite(name: string) {
  if (!/^https?:\/\//i.test(name)) return undefined;
  try {
    return new URL(name);
  } catch {
    return undefined;
  }
}

export function newsroomDisplayName(name: string, brandName?: string) {
  const website = newsroomWebsite(name);
  return website
    ? (brandName && !newsroomWebsite(brandName) ? brandName : website.hostname)
    : name;
}
