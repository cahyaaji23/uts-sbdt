
-- ==========================================
-- DATABASE INITIALIZATION
-- Project: UTS-SBDT
-- Database: inference_db
-- ==========================================

-- Create table for machine learning inference history

CREATE TABLE IF NOT EXISTS public.inference_history (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    user_sub VARCHAR(255) NOT NULL,

    input_data JSONB NOT NULL,

    prediction VARCHAR(255) NOT NULL,

    confidence DOUBLE PRECISION,

    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Index for filtering history by user

CREATE INDEX IF NOT EXISTS idx_inference_user_sub
ON public.inference_history (user_sub);

-- Index for sorting inference history by time

CREATE INDEX IF NOT EXISTS idx_inference_created_at
ON public.inference_history (created_at DESC);

-- Index for searching prediction results

CREATE INDEX IF NOT EXISTS idx_inference_prediction
ON public.inference_history (prediction);

-- ==========================================
-- END DATABASE INITIALIZATION
-- ==========================================
