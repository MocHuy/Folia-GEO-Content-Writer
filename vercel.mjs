const apiOrigin = new URL(process.env.FOLIA_API_ORIGIN || "https://api.folia.pics");

if (apiOrigin.protocol !== "https:" || apiOrigin.href !== `${apiOrigin.origin}/`) {
  throw new Error("FOLIA_API_ORIGIN must be an HTTPS origin without credentials or a path.");
}

export const config = {
  framework: "vite",
  installCommand: "npm ci",
  buildCommand: "FOLIO_OFFLINE_TEST=1 npm run build",
  outputDirectory: "dist",
  rewrites: ["/api", "/preview"].map((path) => ({
    source: `${path}/:rest*`,
    destination: `${apiOrigin.origin}${path}/:rest*`,
  })),
};
