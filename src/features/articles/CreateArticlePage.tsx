import { ArrowLeft } from "lucide-react";
import { PageHeading } from "../../components";
import type { Article, Workspace } from "../../types";
import ArticleComposer from "./ArticleComposer";

export default function CreateArticlePage({
  data,
  connected,
  onCreated,
  onOpenSources,
  onOpenQuestions,
  onOpenCalendar,
  onOpenWordPress,
  navigate,
  onDirtyChange,
}: {
  data: Workspace;
  connected: boolean;
  onCreated: (article: Article) => void;
  onOpenSources: () => void;
  onOpenQuestions?: () => void;
  onOpenCalendar?: () => void;
  onOpenWordPress?: () => void;
  navigate: (hash: string) => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  return (
    <div className="create-article-page">
      <button className="back-link" onClick={() => navigate("articles")}>
        <ArrowLeft size={15} /> Về bài viết
      </button>
      <PageHeading title="Tạo bài viết" />
      <ArticleComposer
        data={data}
        connected={connected}
        onCreated={onCreated}
        onOpenSources={onOpenSources}
        onOpenQuestions={onOpenQuestions ?? (() => navigate("prompt-dedup"))}
        onOpenCalendar={onOpenCalendar}
        onOpenWordPress={onOpenWordPress}
        onDirtyChange={onDirtyChange}
      />
    </div>
  );
}
