import streamlit as st
import numpy as np

from pathlib import Path
from PIL import Image

from ml.inference import predict_change, load_model_if_available


# =====================================
# PAGE CONFIGURATION
# =====================================

st.set_page_config(
    page_title="MineWatch AI",
    page_icon="⛏️",
    layout="wide"
)

st.title("⛏️ MineWatch AI")
st.caption(
    "AI-powered satellite mining change detection "
    "| Environmental monitoring"
)


# =====================================
# LOAD MODEL
# =====================================

@st.cache_resource
def get_model():
    return load_model_if_available()


model = get_model()


# =====================================
# SIDEBAR
# =====================================

with st.sidebar:

    st.header("Analysis Settings")

    if model is not None:

        st.success("Siamese U-Net loaded")

        st.metric(
            "Decision Threshold",
            f"{model.decision_threshold:.2f}"
        )

    else:

        st.warning("Trained model unavailable")

    threshold = st.slider(
        "RGB baseline sensitivity",
        5,
        80,
        25
    )


# =====================================
# IMAGE UPLOAD
# =====================================

st.subheader("Upload Satellite Images")

c1, c2 = st.columns(2)

with c1:
    before_file = st.file_uploader(
        "Before image",
        type=["png", "jpg", "jpeg"]
    )

with c2:
    after_file = st.file_uploader(
        "After image",
        type=["png", "jpg", "jpeg"]
    )


# =====================================
# PREDICTION
# =====================================

if before_file and after_file:

    before = Image.open(before_file).convert("RGB")
    after = Image.open(after_file).convert("RGB")

    if before.size != after.size:

        st.error(
            "Before and after images must have identical dimensions."
        )

        st.stop()

    if st.button("Analyze Mining Changes", type="primary"):

        with st.spinner("Analyzing satellite images..."):

            mask, method = predict_change(
                before,
                after,
                threshold=threshold,
                model=model
            )

        overlay = np.array(after).copy()

        tint = np.zeros_like(overlay)
        tint[:, :, 0] = 255

        overlay[mask] = (
            0.55 * overlay[mask]
            + 0.45 * tint[mask]
        ).astype(np.uint8)

        st.success("Analysis completed!")

        # Metrics

        a, b, c = st.columns(3)

        a.metric(
            "Changed Pixels",
            f"{mask.mean() * 100:.2f}%"
        )

        b.metric(
            "Detected Pixels",
            f"{int(mask.sum()):,}"
        )

        c.metric(
            "Inference Method",
            method
        )

        # Visualization

        st.subheader("Change Detection Results")

        v1, v2, v3 = st.columns(3)

        v1.image(
            before,
            caption="Before Image",
            use_container_width=True
        )

        v2.image(
            after,
            caption="After Image",
            use_container_width=True
        )

        v3.image(
            overlay,
            caption="Detected Changes",
            use_container_width=True
        )

        # Download mask

        mask_image = Image.fromarray(
            mask.astype(np.uint8) * 255
        )

        import io

        buffer = io.BytesIO()
        mask_image.save(buffer, format="PNG")

        st.download_button(
            "Download Change Detection Mask",
            data=buffer.getvalue(),
            file_name="minewatch_change_mask.png",
            mime="image/png"
        )

        st.warning(
            "Detected visual changes do not automatically indicate "
            "environmental damage. Expert verification is required."
        )


# =====================================
# DEMO IMAGES
# =====================================

else:

    st.info(
        "Upload a matched before-and-after satellite image pair "
        "to begin analysis."
    )

    demo = Path("data/demo")

    if (
        (demo / "before.png").exists()
        and (demo / "after.png").exists()
    ):

        if st.button("Load Demo Images"):

            st.session_state["demo_selected"] = True

        if st.session_state.get("demo_selected"):

            before = Image.open(
                demo / "before.png"
            ).convert("RGB")

            after = Image.open(
                demo / "after.png"
            ).convert("RGB")

            mask, method = predict_change(
                before,
                after,
                threshold=threshold,
                model=model
            )

            overlay = np.array(after).copy()

            overlay[mask] = (
                0.55 * overlay[mask]
                + 0.45 * np.array([255, 0, 0])
            ).astype(np.uint8)

            st.image(
                overlay,
                caption=f"Demo Prediction - {method}",
                use_container_width=True
            )