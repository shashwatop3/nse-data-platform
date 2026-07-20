-- V4: Drop redundant revenue column from quarterly_results
-- Data was migrated into the sales column (same values, revenue was the old name)
ALTER TABLE quarterly_results DROP COLUMN IF EXISTS revenue;
