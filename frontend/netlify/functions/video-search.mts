interface YouTubeSearchResponse {
  items?: {
    id?: { videoId?: string };
    snippet?: {
      title?: string;
      channelTitle?: string;
      thumbnails?: { medium?: { url?: string } };
    };
  }[];
}

/** Only signed-in learners may spend YouTube quota. */
async function isSignedIn(req: Request): Promise<boolean> {
  const authorization = req.headers.get('authorization');
  const supabaseUrl = process.env.VITE_SUPABASE_URL;
  const supabaseAnonKey = process.env.VITE_SUPABASE_ANON_KEY;
  if (!authorization || !supabaseUrl || !supabaseAnonKey) return false;

  const res = await fetch(new URL('/auth/v1/user', supabaseUrl), {
    headers: { Authorization: authorization, apikey: supabaseAnonKey },
  });
  return res.ok;
}

export default async (req: Request) => {
  // Read at runtime only. Never reference this key through `import.meta.env` in
  // src/: Vite would inline it into the public bundle and fail secrets scanning.
  const apiKey = process.env.VITE_YOUTUBE_API_KEY;
  if (!apiKey) {
    return Response.json({ message: 'Video search is not configured.' }, { status: 503 });
  }

  const query = new URL(req.url).searchParams.get('q')?.trim().slice(0, 200);
  if (!query) {
    return Response.json({ message: 'Missing search query.' }, { status: 400 });
  }

  try {
    if (!(await isSignedIn(req))) {
      return Response.json({ message: 'Sign in to search for videos.' }, { status: 401 });
    }

    const params = new URLSearchParams({
      part: 'snippet',
      type: 'video',
      maxResults: '4',
      q: query,
    });
    const res = await fetch(`https://www.googleapis.com/youtube/v3/search?${params}`, {
      headers: { 'X-Goog-Api-Key': apiKey },
    });
    if (!res.ok) {
      console.error(`YouTube API returned ${res.status}`);
      return Response.json({ message: `YouTube API returned ${res.status}` }, { status: 502 });
    }

    const json = (await res.json()) as YouTubeSearchResponse;
    const videos = (json.items ?? []).flatMap((it) =>
      it.id?.videoId
        ? [
            {
              id: it.id.videoId,
              title: it.snippet?.title ?? 'Video',
              channelTitle: it.snippet?.channelTitle ?? '',
              thumbnail: it.snippet?.thumbnails?.medium?.url ?? '',
            },
          ]
        : [],
    );
    return Response.json({ videos });
  } catch (err) {
    console.error('Video search failed', err);
    return Response.json({ message: 'Video search is unavailable right now.' }, { status: 502 });
  }
};

export const config = { path: '/api/video-search', method: 'GET' };
