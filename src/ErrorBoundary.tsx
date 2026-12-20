import { Component } from "react";
import type { ErrorInfo, ReactNode } from "react";

export default class ErrorBoundary extends Component<
  { children: ReactNode },
  { failed: boolean }
> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  componentDidCatch(_error: Error, _info: ErrorInfo) {
    /* No content or credentials are copied to telemetry. */
  }
  render() {
    if (this.state.failed)
      return (
        <main className="app-loading">
          <h1>Chưa mở được nội dung này</h1>
          <p>
            Dữ liệu vẫn được lưu. Bạn có thể quay lại bàn biên tập để thử tiếp.
          </p>
          <button
            className="button button-primary"
            onClick={() => {
              window.location.hash = "desk";
              window.location.reload();
            }}
          >
            Về bàn biên tập
          </button>
        </main>
      );
    return this.props.children;
  }
}
