import ApiStatus from "@/components/ApiStatus";

export default function Home() {
  return (
    <main className="flex flex-1 items-center justify-center bg-zinc-50 px-6 dark:bg-black">
      <div className="w-full max-w-2xl py-24">
        <div className="mb-8">
          <ApiStatus />
        </div>

        <h1 className="text-4xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
          Compass
        </h1>
        <p className="mt-4 text-lg leading-8 text-zinc-600 dark:text-zinc-400">
          Ask questions of your documents and get answers grounded in the
          source. Every answer cites where it came from, and when the documents
          do not support an answer, we say so.
        </p>

        <div className="mt-10 rounded-lg border border-zinc-200 bg-white p-6 dark:border-zinc-800 dark:bg-zinc-950">
          <h2 className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
            What we are building
          </h2>
          <ul className="mt-3 space-y-2 text-sm text-zinc-600 dark:text-zinc-400">
            <li>Upload documents and ask questions in plain language.</li>
            <li>Answers grounded in your documents, with citations to the source.</li>
            <li>An honest &ldquo;I don&rsquo;t know&rdquo; when the documents do not cover it.</li>
          </ul>
          <p className="mt-4 text-sm text-zinc-500 dark:text-zinc-500">
            This is the scaffold. The upload and question flow comes next.
          </p>
        </div>
      </div>
    </main>
  );
}
