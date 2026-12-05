import { createContext, useContext, type ReactNode } from "react";
import { createPortal } from "react-dom";

export type PageKey =
  | "dashboard"
  | "products"
  | "fields"
  | "imports"
  | "proposals"
  | "search"
  | "settings";
export const PAGE_TITLES: Record<PageKey, string> = {
  dashboard: "总览工作台",
  products: "产品知识库",
  fields: "字段词典",
  imports: "资料审核",
  proposals: "修改审核",
  search: "检索与证据",
  settings: "检索与 MCP 设置",
};
export const WorkspaceContext = createContext<{
  active: boolean;
  actions: HTMLElement | null;
  navigate: (page: PageKey, productId?: string) => void;
}>({ active: true, actions: null, navigate: () => {} });
export const useWorkspace = () => useContext(WorkspaceContext);
export function PageActions({ children }: { children: ReactNode }) {
  const { active, actions } = useWorkspace();
  return active && actions ? createPortal(children, actions) : null;
}
export function PageHeading({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {children}
    </div>
  );
}
