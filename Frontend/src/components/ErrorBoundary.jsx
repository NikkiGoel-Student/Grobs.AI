import { Component } from 'react';
import { Button } from './ui';

export default class ErrorBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  componentDidCatch(error) { console.error(error); }
  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div role="alert" className="mx-auto max-w-md py-24 text-center">
        <h1 className="text-xl font-semibold text-white">This page stopped working</h1>
        <p className="mt-2 mb-6 text-slate-300">Your saved data is safe. Reload the page to continue.</p>
        <Button onClick={() => window.location.reload()}>Reload</Button>
      </div>
    );
  }
}
