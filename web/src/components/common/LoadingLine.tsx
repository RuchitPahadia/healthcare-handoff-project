import React from 'react'

/**
 * Says that the rows below still belong to the filter or search before. It keeps its
 * height, so that the list does not jump while somebody types.
 */
export const LoadingLine: React.FC<{ show: boolean }> = ({ show }) => (
  <p role="status" className="min-h-6 text-sm text-muted">
    {show && 'Loading...'}
  </p>
)
