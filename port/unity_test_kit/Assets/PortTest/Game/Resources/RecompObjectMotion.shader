// PORT (wp-recomp) - NOT recovered code: object motion vectors for the spectator's Motion Blur
// (PortTest.RecompObjectMotionPass). Pass 0 draws a mesh (rigid, skinned through DrawRenderer, or a canvas quad) into
// URP's motion-vector texture: current position with URP's non-jittered view-projection, previous position = the world
// position moved back by the renderer's world-space motion since the previous frame (_RecompPrevFromCurrent = previous
// matrix x inverse current matrix, tracked by the kit, set per draw; round 16 - independent of which object space the
// engine uses, so it also works for skinned vertices) and URP's previous view-projection; output = forward
// motion in UV units, exactly as URP's CalcNdcMotionVectorFromCsPositions (MotionVectorsCommon.hlsl). No depth
// attachment test (round 13's ZTest against the motion-vector depth may have rejected every fragment): a fragment more
// than 2 cm (+1 % of its distance) behind the scene depth (_CameraDepthTexture, which the object itself is in) is
// discarded, so hidden parts do not mark what is in front of them. Pass 1 (debug) fills the target with (0.01, 0).
// Pass 2 (round 18, trails) is pass 0 with every vertex shifted in screen space by _RecompSweep (-1..1) x
// _RecompSweepScale (URP's motion blur intensity) x the vertex's own screen motion: drawn several times per moving
// object it paints the object's velocity over the band URP's gather needs to show the object's color beyond its
// silhouette; the same depth rule keeps nearer surfaces (a static object in front of the path) untouched.
// Object motion is clamped to _RecompMaxMotion x the target height per frame (0 = no clamp) in passes 0 and 2.
// In a Resources folder, so it is in the player without any other reference.
Shader "Hidden/PortTest/RecompObjectMotion"
{
    HLSLINCLUDE
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"

    float4x4 _RecompPrevFromCurrent;
    float _RecompMaxMotion;
    float _RecompSweep;
    float _RecompSweepScale;

    struct Attributes
    {
        float4 positionOS : POSITION;
    };

    struct Varyings
    {
        float4 positionCS : SV_POSITION;
        float4 currentCS : TEXCOORD0;
        float4 previousCS : TEXCOORD1;
        float eyeDepth : TEXCOORD2;
    };

    // a screen motion in NDC (-1..1 across the target), clamped to _RecompMaxMotion of the target height
    float2 ClampNdcMotion(float2 ndc)
    {
        if (_RecompMaxMotion <= 0.0)
            return ndc;
        float2 px = ndc * 0.5 * _ScreenSize.xy;
        float len = length(px);
        float maxPx = _RecompMaxMotion * _ScreenSize.y;
        return len > maxPx ? ndc * (maxPx / len) : ndc;
    }

    Varyings MotionVert(float3 positionOS, float sweep)
    {
        Varyings output;
        float3 positionWS = TransformObjectToWorld(positionOS);
        output.positionCS = TransformWorldToHClip(positionWS);
        output.currentCS = mul(_NonJitteredViewProjMatrix, float4(positionWS, 1.0));
        output.previousCS = mul(_PrevViewProjMatrix, mul(_RecompPrevFromCurrent, float4(positionWS, 1.0)));
        output.eyeDepth = -TransformWorldToView(positionWS).z;
        if (sweep != 0.0)
        {
            float2 motion = ClampNdcMotion(output.currentCS.xy / output.currentCS.w - output.previousCS.xy / output.previousCS.w);
            // the drawing matrix may flip y relative to the non-jittered one (render-to-texture): follow its y row
            float flipY = dot(UNITY_MATRIX_VP[1].xyz, _NonJitteredViewProjMatrix[1].xyz) < 0.0 ? -1.0 : 1.0;
            motion.y *= flipY;
            output.positionCS.xy += sweep * _RecompSweepScale * motion * output.positionCS.w;
        }
        return output;
    }

    float4 MotionFrag(Varyings input) : SV_Target
    {
        float2 uv = GetNormalizedScreenSpaceUV(input.positionCS);
        float sceneEye = LinearEyeDepth(SampleSceneDepth(uv), _ZBufferParams);
        if (input.eyeDepth > sceneEye + 0.02 + 0.01 * sceneEye)
            discard;
        float2 current = input.currentCS.xy / input.currentCS.w;
        float2 previous = input.previousCS.xy / input.previousCS.w;
        float2 velocity = ClampNdcMotion(current - previous);
        #if UNITY_UV_STARTS_AT_TOP
        velocity.y = -velocity.y;
        #endif
        return float4(velocity * 0.5, 0.0, 0.0);
    }
    ENDHLSL

    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" }
        Pass
        {
            Name "RecompObjectMotion"
            Cull Back
            ZWrite Off
            ZTest Always
            ColorMask RG

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment MotionFrag
            #pragma target 3.5

            Varyings vert(Attributes input)
            {
                return MotionVert(input.positionOS.xyz, 0.0);
            }
            ENDHLSL
        }

        Pass
        {
            Name "RecompDebugFill"
            Cull Off
            ZWrite Off
            ZTest Always
            ColorMask RG

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.5

            float4 vert(uint id : SV_VertexID) : SV_POSITION
            {
                float2 p = float2((id << 1) & 2, id & 2);
                return float4(p * 2.0 - 1.0, UNITY_NEAR_CLIP_VALUE, 1.0);
            }

            float4 frag() : SV_Target
            {
                return float4(0.01, 0.0, 0.0, 0.0);
            }
            ENDHLSL
        }

        Pass
        {
            Name "RecompObjectSweep"
            Cull Back
            ZWrite Off
            ZTest Always
            ColorMask RG

            HLSLPROGRAM
            #pragma vertex vert
            #pragma fragment MotionFrag
            #pragma target 3.5

            Varyings vert(Attributes input)
            {
                return MotionVert(input.positionOS.xyz, _RecompSweep);
            }
            ENDHLSL
        }
    }
}
