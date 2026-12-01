import { Component, type ErrorInfo, type ReactNode } from 'react'

type Props = {
  children: ReactNode
}

type State = {
  hasError: boolean
  errorName: string
  errorMessage: string
}

function sanitizeDiagnostic(message: string): string {
  // Keep diagnostics short and free of user content / tokens.
  return message
    .replace(/Bearer\s+[A-Za-z0-9._\-]+/gi, 'Bearer [redacted]')
    .replace(/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[email]')
    .slice(0, 240)
}

export class AppErrorBoundary extends Component<Props, State> {
  state: State = {
    hasError: false,
    errorName: '',
    errorMessage: '',
  }

  static getDerivedStateFromError(error: Error): State {
    return {
      hasError: true,
      errorName: error?.name || 'Error',
      errorMessage: sanitizeDiagnostic(error?.message || ''),
    }
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    if (import.meta.env.DEV) {
      // Developer console only — never render user question text here.
      console.error('[TaxYar ErrorBoundary]', error.name, sanitizeDiagnostic(error.message), info.componentStack)
    }
  }

  private retry = () => {
    this.setState({ hasError: false, errorName: '', errorMessage: '' })
  }

  render() {
    if (!this.state.hasError) return this.props.children

    return (
      <div
        dir="rtl"
        lang="fa"
        className="flex min-h-screen items-center justify-center bg-bg px-4 text-text"
        role="alert"
      >
        <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-8 text-center">
          <h1 className="text-xl font-bold">خطایی در نمایش صفحه رخ داده است</h1>
          <p className="mt-3 text-sm leading-7 text-text-muted">
            لطفاً دوباره تلاش کنید. در صورت ادامه مشکل، صفحه را بازخوانی کنید.
          </p>
          <button
            type="button"
            onClick={this.retry}
            className="mt-6 rounded-xl bg-accent px-5 py-2.5 text-sm font-medium"
          >
            تلاش مجدد
          </button>
          {import.meta.env.DEV && this.state.errorMessage ? (
            <p className="mt-4 text-xs text-text-muted ltr-isolate" data-testid="error-diagnostic">
              {this.state.errorName}: {this.state.errorMessage}
            </p>
          ) : null}
        </div>
      </div>
    )
  }
}
