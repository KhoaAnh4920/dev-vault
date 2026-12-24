import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ItemStream } from "@/components/ItemStream";
import { TopicNav } from "@/components/TopicNav";
import { fetchItems } from "@/lib/server-api";
import { findTopic, type Topic } from "@/lib/topics";

type Props = { params: Promise<{ slug: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  return { title: findTopic((await params).slug)?.label ?? "Chuyên mục" };
}

export default async function CategoryPage({ params }: Props) {
  const topic = findTopic((await params).slug);
  if (!topic) notFound();
  return (
    <>
      <TopicNav active={topic.slug} />
      <section className="section">
        <div className="section-head">
          <h1>{topic.label}</h1>
        </div>
        <TopicStream topic={topic} />
      </section>
    </>
  );
}

async function TopicStream({ topic }: { topic: Topic }) {
  const page = await fetchItems(topic.query);
  if (!page) return <p className="empty">Không tải được tin. Thử lại sau ít phút.</p>;
  if (!page.items.length) return <p className="empty">Chuyên mục này chưa có bài nào.</p>;
  return <ItemStream key={topic.slug} query={topic.query} initial={page} />;
}
