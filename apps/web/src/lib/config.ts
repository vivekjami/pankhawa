import { env } from '$env/dynamic/public';

/** Where the published data lives: `https://data.<domain>` in production, `/sample` locally. */
export const DATA_BASE: string = (env.PUBLIC_DATA_BASE || '/sample').replace(/\/$/, '');
