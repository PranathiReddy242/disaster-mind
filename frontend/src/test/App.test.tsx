import { describe, expect, it } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { App } from '@/App';

describe('Disaster Mind Frontend', () => {
  it('renders login page with English/Telugu switcher and demo buttons', () => {
    render(<App />);
    expect(screen.getByText('Disaster Mind')).toBeInTheDocument();
    expect(screen.getByText('Demo Citizen')).toBeInTheDocument();
    expect(screen.getByText('Demo Responder')).toBeInTheDocument();
    expect(screen.getByText('Demo Admin')).toBeInTheDocument();

    const langBtn = screen.getByRole('button', { name: /తెలుగు/i });
    fireEvent.click(langBtn);
    expect(screen.getByText('డిజాస్టర్ మైండ్')).toBeInTheDocument();
  });
});
